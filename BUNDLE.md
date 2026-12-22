# HabitOS Plus

The public page at `/bundle` includes an interactive sample day. A one-time upgrade unlocks unlimited habits and tasks. New purchases and promo codes work independently of the legacy PDF.

## Configure the existing Render service

Set these in the service's **Environment**. For local development, the application also reads a private `.env.local`.

| Setting | Value |
| --- | --- |
| `SECRET_KEY` | A fresh, random secret of at least 32 characters. Changing it signs existing sessions out. |
| `MONGO_URI` | Your private MongoDB connection string with the HabitOS database name. |
| `BUNDLE_MODE` | Start with `sandbox` on a staging service. Use `live` for live PayPal checkout. Default `off` disables PayPal. UPI review is configured separately. |
| `BUNDLE_ORIGIN` | Public HTTPS origin of this service. Render's `RENDER_EXTERNAL_URL` also works. |
| `BUNDLE_KIT_B64` | Optional legacy PDF for previous customers, encoded as Base64. Alternatively, mount the private PDF outside static assets and supply its absolute path in `BUNDLE_KIT_PATH`. |
| `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET` | Credentials for the merchant's REST app in the matching sandbox or live environment. |

The free tier allows two active habits and two open tasks. Finishing or deleting a task frees its slot. Completed items remain in Done until reopened or deleted. Archived habits also release their slots.

## Purchase and delivery

PayPal checkout uses a saved order. HabitOS checks the payment with the provider before unlocking access. Users can return to the plan page with the same account to check a pending payment. Sandbox and live orders use separate records.

## Free access promo code

Set `BUNDLE_PROMO_CODE` to a private code in Render. Anyone who knows it can claim access. Redemption is case-insensitive and idempotent for each account.

## Regional checkout and manual UPI review

The offer starts without a price. Region selection shows INR 150 and the supplied QR for India, or USD 1.61 and PayPal outside India. Set `UPI_REVIEWER_EMAILS` to a comma-separated list of verified owner emails; this enables UPI submissions. The default QR asset is `/static/images/upi-qr.png` (`UPI_QR_URL` can override it). Do not put the uncropped source image in the repository.

A 12-digit transaction reference creates a pending claim only. The verified owner visits `/bundle/upi/review`, verifies actual bank receipt and the full amount, then explicitly approves. References are reserved uniquely to prevent reuse across accounts. A screenshot or submitted reference alone never grants access. Existing paid entitlements are preserved. The reviewer must register and verify the allowlisted email before using the review page.

The web app can be installed using the browser's installation menu. The root-scoped worker caches static assets only; account and payment pages are never cached. Install icons are included at 192px and 512px. Free hosting still has server wake-up delays.
