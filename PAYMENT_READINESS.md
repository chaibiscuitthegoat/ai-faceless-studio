# Payment and PRO activation readiness

## Current launch mode: OFFLINE

The application must launch without collecting money. Keep this server setting:

```env
STUDIO_PAYMENTS_ENABLED=false
```

When unset or set to any value other than `true`, the paid-plan activation endpoint returns HTTP 503. This is a server-side fail-closed guard; hiding a button in the web client is not a security control.

## What works while payments are offline

- Free allowance and server-side usage enforcement remain available.
- The optional, user-accepted 7-day PRO trial remains separate from paid access.
- Jupiter, Saturn, and Neptune may be displayed as future plan choices.
- Upgrade requests are requests for information/interest only. They do not collect payment, change entitlements, or start a subscription.
- There is no checkout, card collection, UPI collection, automatic renewal, or automatic trial-to-paid conversion.

## Before enabling paid access

An eligible adult account owner must arrange and approve the merchant relationship, legal terms, provider billing, and business/payment account. Do not use a personal wallet or a teen's personal payment account as a SaaS merchant checkout.

The deployment owner must complete all of these steps:

1. Select a payment provider that supports the intended business and region, and confirm its current merchant eligibility, fees, settlement, refund, dispute, and subscription rules.
2. Configure provider credentials only in the server-side secret manager. Never put secrets in browser code, source control, or chat.
3. Implement a hosted checkout flow with explicit user confirmation and clear plan, amount, currency, billing period, cancellation, and refund terms.
4. Verify signed provider webhooks on the server. Validate signature, event identity, amount, currency, merchant account, payment status, and the intended customer/plan mapping.
5. Make webhook processing idempotent and persist provider event IDs and payment references. Do not trust a browser redirect or client-supplied payment reference as proof of payment.
6. Activate paid entitlements only after a verified successful payment event. Handle refunds, chargebacks, cancellations, expiry, and failed renewals by updating access safely.
7. Add integration tests for invalid signatures, replayed events, wrong amounts/currencies, duplicate events, pending/failed payments, refunds, and entitlement expiry.
8. Complete an adult/account-owner-approved sandbox test and production smoke test before enabling the feature flag.

## Important limitation of the current admin endpoint

`POST /api/admin/entitlements/activate-paid` is a privileged manual activation operation. It is not a payment gateway, does not verify provider webhooks, and must not be exposed to customers or called automatically from a checkout redirect. The feature flag only removes the offline guard; it does not create payment verification. Keep it false until a real server-side verified payment workflow has been implemented and reviewed.

## Launch checklist

- [x] Payments default to offline.
- [x] Paid activation is blocked server-side while offline.
- [x] Free quota and optional trial are independent of payment setup.
- [x] Upgrade requests do not activate paid access.
- [ ] Adult/account-owner-approved merchant provider and account.
- [ ] Hosted checkout and explicit confirmation.
- [ ] Signed, idempotent webhook verification.
- [ ] Refund/cancellation/expiry handling.
- [ ] End-to-end sandbox tests and production approval.
- [ ] Enable paid access only after all checks pass.

A successful CI run proves code checks and builds passed; it does not mean a merchant account, gateway, or live payment integration exists.
