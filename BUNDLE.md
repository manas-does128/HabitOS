# Enable the HabitOS and SprintSpace bundle

The existing HabitOS service serves the public offer at `/bundle`. One purchase grants the buying account access to the website and the four-page PDF. The configured prices are ₹150 through Razorpay for India and US$1.61 through PayPal for international buyers. The USD price is fixed. It was rounded using the [Reserve Bank of India exchange rate](https://www.rbi.org.in/?Id=3934) of ₹92.9318 per US dollar on 2 December 2026.

## Configure the existing Render service

Set these in the service's **Environment**. For local development, the application also reads a private `.env.local`.

| Setting | Value |
| --- | --- |
| `SECRET_KEY` | A fresh, random secret of at least 32 characters. Changing it signs existing sessions out. |
| `MONGO_URI` | Your private MongoDB connection string with the HabitOS database name. |
| `BUNDLE_MODE` | Start with `sandbox` on a staging service. Use `live` when ready to require payment. Default `off` offers the free tier while checkout is unavailable. |
| `BUNDLE_ORIGIN` | Public HTTPS origin of this service. Render's `RENDER_EXTERNAL_URL` also works. |
| `BUNDLE_KIT_B64` | Base64 of the complete SprintSpace kit PDF. Alternatively, mount the private PDF outside static assets and supply its absolute path in `BUNDLE_KIT_PATH`. |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | A matching pair from the merchant dashboard. Use test keys in sandbox and live keys in production. |
| `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET` | Credentials for the merchant's REST app in the matching sandbox or live environment. |

Configure either provider to offer that checkout option. Configure both to offer both regions. On macOS, run the following command locally inside the checkout to put the kit value on the clipboard, then paste it into the private Render environment field.

```sh
base64 -i private/sprintspace_habit_starter_kit.pdf | tr -d '\n' | pbcopy
```

All accounts can use one active habit and one saved task for free. A verified purchase unlocks additional habits and tasks. Existing entries remain usable, and accounts already above the limit must upgrade before adding more. Deleting a task or archiving a habit frees its slot. Existing habits and tasks stay in MongoDB. The first visit to Tasks imports the account's old tracker entries. Previously solved problems appear under Done.

## Purchase and delivery

A buyer signs in, selects the applicable provider and approves a single payment on its hosted checkout. HabitOS checks the saved order against the merchant API after return. A buyer who closes the tab can return to `/bundle` and use **Check payment**. Keep the same account and provider while a purchase is pending. Completed purchases can reopen the dashboard and download the kit from the sidebar. Sandbox and live purchases have separate records.

Before launch, use sandbox buyer accounts on staging to complete one purchase with each enabled provider. Check the return, PDF download, and access after signing in again. Use a private copy of the production configuration. Rotate any real credentials previously committed to repository history before accepting payments.


## Free access promo code

Set `BUNDLE_PROMO_CODE` to a long private code in Render. Share it only with the users you want to receive free access and the kit. Redemption is case-insensitive and each account can redeem it once. Keep it secret: anyone who gets the code can claim the offer. This is a single shared code, not individualized codes.

## Regional checkout and manual UPI review

The offer starts without a price. Region selection shows INR 150 and the supplied QR for India, or USD 1.61 and PayPal outside India. Set `UPI_REVIEWER_EMAILS` to a comma-separated list of verified owner emails; this enables UPI submissions. The default QR asset is `/static/images/upi-qr.png` (`UPI_QR_URL` can override it). Do not put the uncropped source image in the repository.

A 12-digit transaction reference creates a pending claim only. The verified owner visits `/bundle/upi/review`, verifies actual bank receipt and the full amount, then explicitly approves. References are reserved uniquely to prevent reuse across accounts. A screenshot or submitted reference alone never grants access. Existing paid entitlements are preserved. The reviewer must register and verify the allowlisted email before using the review page.

The web app can be installed using the browser's installation menu. The root-scoped worker caches static assets only; account and payment pages are never cached. Install icons are included at 192px and 512px. Free hosting still has server wake-up delays.
