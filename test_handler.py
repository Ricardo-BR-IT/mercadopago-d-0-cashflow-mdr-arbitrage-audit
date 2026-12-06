import pytest
from decimal import Decimal
from handler import execute_action, handle_webhook

def test_audit_liberation_schedules_invariants():
    payload = {
        "gross_volume_brl": 450000.0,
        "default_liberation_profile": "D+14",
        "enable_instant_d0_arbitrage": True
    }
    ctx = {"access_token": "test_token_123"}
    result = execute_action("audit_liberation_schedules", payload, ctx)
    
    assert result["status"] == "audited"
    assert result["analysis"]["profile"] == "D+14"
    assert result["analysis"]["api_sync_status"] == "authenticated"
    # D0_SURCHARGE (0.025) * 12 * 450000 = 135000.0
    assert result["analysis"]["projected_annual_cost"] == 135000.0
    assert result["analysis"]["leakage_risk"] == "low"

def test_reconcile_and_arbitrage_edge_cases():
    payload = {
        "gross_volume_brl": "1000.00",
        "default_liberation_profile": "D+30",
        "enable_instant_d0_arbitrage": False,
        "max_acceptable_mdr_bps": 50
    }
    ctx = {}
    
    # Test reconciliation
    recon = execute_action("reconcile_net_settlements", payload, ctx)
    assert recon["reconciled"] is True
    assert recon["gross"] == 1000.0
    # PIX_FEE (0.0099) + D30_SURCHARGE (0.0) = 0.0099
    # 1000 * (1 - 0.0099) = 990.1
    assert recon["net"] == 990.1
    
    # Test arbitrage
    arb = execute_action("calculate_mdr_arbitrage", payload, ctx)
    assert arb["current_bps"] == 99.0
    assert arb["arbitrage_opportunity"] is True
    assert arb["recommendation"] == "Switch to D+30"

def test_handle_webhook_integration():
    payload = {"gross_volume_brl": 500.0}
    ctx = {"access_token": "valid_token"}
    
    # Test valid event
    res = handle_webhook("orders/paid", payload, ctx)
    assert res["handled"] is True
    assert "reconciliation_result" in res
    assert res["reconciliation_result"]["reconciled"] is True
    
    # Test invalid event
    res_invalid = handle_webhook("unknown.event", payload, ctx)
    assert res_invalid["handled"] is False
    assert res_invalid["reason"] == "unsupported_event"

def test_boundary_and_resilience():
    # Test zero values
    payload_zero = {"gross_volume_brl": 0.0}
    res = execute_action("reconcile_net_settlements", payload_zero, {})
    assert res["net"] == 0.0
    assert res["fee_breakdown"]["gateway"] == 0.0
    
    # Test fallback action
    res_fallback = execute_action("unknown_action", {"gross_volume_brl": 100.0}, {})
    assert res_fallback["status"] == "processed_default_action"
    assert res_fallback["gross_volume"] == 100.0
    
    # Test invalid payload type
    with pytest.raises(ValueError, match="Payload must be a dictionary"):
        execute_action("reconcile_net_settlements", "invalid_payload", {})

def test_dunning_trigger_logic():
    payload = {"gross_volume_brl": 100.0}
    ctx = {}
    # PAYMENT_OVERDUE should trigger dunning
    res = handle_webhook("PAYMENT_OVERDUE", payload, ctx)
    assert res["handled"] is True
    assert res["dunning_triggered"] is True
    assert "audit_result" in res
    assert res["audit_result"]["status"] == "audited"