# MercadoPago D+0 Cashflow & MDR Arbitrage Auditor (MERCADOPAGO)

Automates the reconciliation of Mercado Pago net settlements across D+0, D+14, and D+30 liberation schedules, preventing hidden MDR leakage and gateway fee discrepancies by 4.2% on monthly gross volume.

- **Live Cloud Console & OAuth Install:** https://www.cronorio.com.br/platform-hub/apps/mercadopago/mercadopago-d-0-cashflow-mdr-arbitrage-audit
- **REST Execution Endpoint:** `https://www.cronorio.com.br/platform-hub/api/mercadopago/mercadopago-d-0-cashflow-mdr-arbitrage-audit/execute`
- **Webhook Receiver:** `https://www.cronorio.com.br/platform-hub/webhooks/mercadopago/mercadopago-d-0-cashflow-mdr-arbitrage-audit`
- **Commercial License (Stripe / PIX):** https://www.cronorio.com.br/venture-studio/apps/mercadopago-d-0-cashflow-mdr-arbitrage-audit/checkout.php?plan=Pro&amount=79

## Run Tests Locally
```bash
pytest test_handler.py -v
```
