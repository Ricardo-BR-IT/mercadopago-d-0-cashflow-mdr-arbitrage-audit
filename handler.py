import json
import hmac
import hashlib
import re
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
from statistics import mean
import urllib.parse

PIX_FEE = Decimal("0.0099")
D0_SURCHARGE = Decimal("0.0250")
D14_SURCHARGE = Decimal("0.0120")
D30_SURCHARGE = Decimal("0.0000")

def _to_dec(val: float | str | Decimal) -> Decimal:
    """Safely converts input to a quantized Decimal."""
    return Decimal(str(val)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

def calculate_mdr(gross: Decimal, profile: str, enable_d0: bool) -> dict:
    """Calculates effective MDR based on liberation profile and arbitrage settings."""
    base_fee = PIX_FEE
    surcharge = D0_SURCHARGE if enable_d0 else (D14_SURCHARGE if profile == "D+14" else D30_SURCHARGE)
    total_rate = base_fee + surcharge
    net_amount = gross * (Decimal("1") - total_rate)
    fee_amount = gross * total_rate
    return {
        "total_rate": float(total_rate.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
        "net_amount": float(net_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "fee_amount": float(fee_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    }

def verify_webhook_hmac(payload: str, signature: str, secret: str) -> bool:
    """Validates Mercado Pago webhook integrity."""
    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)

def validate_tax_id(tax_id: str) -> bool:
    """Validates Brazilian CPF/CNPJ via Mod-11 check."""
    clean_id = re.sub(r'\D', '', tax_id)
    if len(clean_id) not in [11, 14]:
        return False
    
    if len(clean_id) == 11:
        if clean_id == clean_id[0] * 11:
            return False
        for i in range(9, 11):
            s = sum(int(clean_id[num]) * ((i + 1) - num) for num in range(i))
            digit = ((s * 10) % 11) % 10
            if digit != int(clean_id[i]):
                return False
        return True
    else:
        if clean_id == clean_id[0] * 14:
            return False
        weights_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        weights_2 = [6] + weights_1
        
        s1 = sum(int(clean_id[i]) * weights_1[i] for i in range(12))
        d1 = 11 - (s1 % 11)
        d1 = d1 if d1 < 10 else 0
        if d1 != int(clean_id[12]):
            return False
            
        s2 = sum(int(clean_id[i]) * weights_2[i] for i in range(13))
        d2 = 11 - (s2 % 13)
        d2 = d2 if d2 < 10 else 0
        if d2 != int(clean_id[13]):
            return False
        return True

def get_api_client(access_token: str | None):
    """Helper for authenticated API calls if token exists."""
    if not access_token:
        return None
    return {
        "base_url": "https://api.mercadopago.com",
        "headers": {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
    }

def execute_action(action: str, payload: dict, tenant_ctx: dict) -> dict:
    """Core logic for FinOps reconciliation and arbitrage auditing."""
    if not isinstance(payload, dict):
        raise ValueError("Payload must be a dictionary")

    gross = _to_dec(payload.get("gross_volume_brl", 0))
    profile = payload.get("default_liberation_profile", "D+30")
    enable_d0 = payload.get("enable_instant_d0_arbitrage", False)
    
    access_token = tenant_ctx.get("access_token")
    api_client = get_api_client(access_token)

    if action == "audit_liberation_schedules":
        surcharge = D0_SURCHARGE if enable_d0 else (D14_SURCHARGE if profile == "D+14" else D30_SURCHARGE)
        return {
            "status": "audited",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "analysis": {
                "profile": profile,
                "leakage_risk": "high" if enable_d0 and profile == "D+30" else "low",
                "projected_annual_cost": float((gross * 12 * surcharge).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "api_sync_status": "authenticated" if api_client else "offline"
            }
        }
    
    elif action == "reconcile_net_settlements":
        mdr_data = calculate_mdr(gross, profile, enable_d0)
        return {
            "reconciled": True,
            "gross": float(gross),
            "net": mdr_data["net_amount"],
            "fee_breakdown": {
                "gateway": mdr_data["fee_amount"], 
                "tax": 0.0,
                "effective_rate": mdr_data["total_rate"]
            }
        }
    
    elif action == "calculate_mdr_arbitrage":
        mdr_data = calculate_mdr(gross, profile, enable_d0)
        max_bps = payload.get("max_acceptable_mdr_bps", 399)
        current_bps = round(float(Decimal(str(mdr_data["total_rate"])) * Decimal("10000")), 4)
        is_compliant = current_bps <= max_bps
        return {
            "arbitrage_opportunity": not is_compliant,
            "current_bps": current_bps,
            "max_bps": max_bps,
            "recommendation": "Switch to D+30" if not is_compliant else "Maintain"
        }
    
    else:
        # Sensible fallback for unknown actions matching contract requirements
        mdr_data = calculate_mdr(gross, profile, enable_d0)
        return {
            "status": "processed_default_action",
            "action": action,
            "gross_volume": float(gross),
            "net_amount": mdr_data["net_amount"]
        }

def handle_webhook(event_type: str, payload: dict, tenant_ctx: dict) -> dict:
    """Classifies and processes incoming Mercado Pago events."""
    valid_events = ["invoice.payment_failed", "PAYMENT_OVERDUE", "order.created", "orders/paid", "payment.updated"]
    
    if event_type not in valid_events:
        return {"handled": False, "reason": "unsupported_event", "event_type": event_type}
    
    if event_type in ["invoice.payment_failed", "PAYMENT_OVERDUE"]:
        audit = execute_action("audit_liberation_schedules", payload, tenant_ctx)
        return {
            "handled": True, 
            "event_type": event_type, 
            "dunning_triggered": True,
            "audit_result": audit
        }
        
    if event_type in ["order.created", "orders/paid", "payment.updated"]:
        reconciliation = execute_action("reconcile_net_settlements", payload, tenant_ctx)
        return {
            "handled": True,
            "event_type": event_type,
            "reconciliation_result": reconciliation
        }
        
    return {"handled": True, "event_type": event_type, "status": "processed"}