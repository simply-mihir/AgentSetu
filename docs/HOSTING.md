# Put the demo online for free

About 20 minutes. The result is a public link that anyone can open, with invented money only.

| Part | Host | Free plan (checked December 2026) |
| :--- | :--- | :--- |
| Web app | [Vercel](https://vercel.com/docs/plans/hobby) Hobby | 100 GB of traffic a month. For personal, non-commercial use |
| API | [Render](https://render.com/docs/free) Free | 512 MB, 750 hours a month, 5 GB of traffic. **Stops after 15 minutes without visitors** |
| Database | [Neon](https://neon.com/docs/introduction/plans) Free | 1 GB, and 400 hours a month at the smallest size. Does not expire |

**Staying awake.** Between 8:00 and 24:00 in India (`AWAKE_HOURS` in `render.yaml`), the API calls its own address every 10 minutes, so Render does not stop it. A [GitHub workflow](../.github/workflows/wake-demo.yml) wakes it every morning. At night, or after Render stopped it for another reason, the first visitor waits about a minute. The web app says so and continues by itself.

**Watch the hours.** All free services of a Render workspace share the 750 hours. `8-24` uses up to 496 of them, and `0-24` up to 744, which leaves nothing for a second service. Without hours left, Render stops **all** of them until the next month. The Billing page shows how many are used.

GitHub turns the workflow off after 60 days without a commit. It can be turned on again on the Actions page.

Not chosen: Render's free database is deleted after 30 days, and hosting the web app there would make it sleep too.

## 1. Database (Neon)

1. Create a project named `agentsetu-demo` in **AWS Singapore**. Use a new project, not one that you develop with.
2. Under the compute settings, set the maximum size to **0.25 CU**. Larger sizes use up the free hours faster.
3. Choose **Connect**, turn **Connection pooling** off, and copy the connection string. It contains a password, so paste it only into Render.

## 2. API (Render)

1. Sign in with GitHub, then choose **New → Blueprint** and select this repository. Render reads [render.yaml](../render.yaml).
2. Paste the Neon string as `DATABASE_URL` and apply. Keys are generated for you. The tables are created at the first start.
3. Wait until the service is live, then copy its address, for example `https://agentsetu-api.onrender.com`. `/health` should answer `"status": "ok"`.
4. Give Render access to the repository, or it never hears about new versions. On GitHub, open [Render's installation page](https://github.com/apps/render/installations/select_target), choose your account, add this repository under **Repository access** and save. A public repository deploys once without this step, so the gap is easy to miss.

You need no payment method. Without one, Render stops the service instead of charging you if you go over the traffic limit.

## 3. Web app (Vercel)

1. Choose **Add New → Project**, connect GitHub, and import this repository. If the folder list in the next step stays empty, GitHub is not connected yet.
2. Set **Root Directory** to `apps/web`.
3. Add the environment variable `NEXT_PUBLIC_API_URL` with the address from step 2, without a slash at the end.
4. Deploy, choose **Continue to Project**, and copy the address under **Domains**. Vercel adds letters when a name is taken, as in `https://agentsetu-mu.vercel.app`, so do not guess it.

## 4. Connect the two

In Render, open the service's **Environment** page, add `FRONTEND_URL` with the Vercel address (no slash at the end), and save. Buyers return to this address after they pay, so payments do not work before this step.

## 5. Try it

Open the Vercel address, choose **Try as buyer**, buy something and pay on the simulated page. Then ask for a refund.

## Optional

**Razorpay's test page instead of the simulated one.** Add `RAZORPAY_KEY_ID` (it must start with `rzp_test_`) and `RAZORPAY_KEY_SECRET` in Render. In Razorpay's dashboard, in **Test Mode**, add a webhook:

- Address: `https://YOUR-API.onrender.com/v1/webhooks/razorpay`
- Events: `payment_link.paid`, `payment_link.expired`, `payment.failed`
- Secret: the value of `RAZORPAY_WEBHOOK_SECRET` from Render's Environment page

Visitors then see Razorpay's own page and choose *Netbanking → any bank → Success*. The simulated page is quicker for people who only want a look.

**A language model.** Add `OPENAI_API_KEY`, and `OPENAI_BASE_URL` and `OPENAI_MODEL` for another provider. Visitors use up its allowance. Built-in rules understand requests without it.

**Email.** Render's free plan blocks the usual mail ports 465 and 587. Use a provider that also accepts port 2525, and set `SMTP_PORT=2525`. Without email, "Forgot password" says that it is unavailable.

**No waiting at night either.** Change the service to a paid instance in Render for the weeks when you apply. Background jobs still pause without visitors (`JOBS_IDLE_MINUTES`), so the free database keeps enough hours.

## Good to know

- New versions go online by themselves: Render waits until the checks on `main` pass, Vercel does not.
- If Render misses a version, open the Blueprint and choose **Manual sync**. Then check that Render still has access to the repository on GitHub.
- The demo keeps `APP_MODE=demo`. Live Razorpay keys are refused.
- Visitors can create accounts. Ask people to use the demo buttons rather than their real details.
- To start over, delete the Neon project, create a new one and replace `DATABASE_URL`.
