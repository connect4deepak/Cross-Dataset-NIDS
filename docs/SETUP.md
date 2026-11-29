# One-time setup

Never paste a token into code, a notebook or a chat. Only into the GitHub, Hugging Face or Render secret boxes.

## 1. Hugging Face (done)

| Repository | Visibility | Tag |
|---|---|---|
| `connect4deepak/nids-model-registry` (model) | public | `v1.0.0` |
| `connect4deepak/nids-replay` (dataset) | public | `v1.0.0` |

Both are public, so the pipeline and the app need **no** Hugging Face token to download them.

## 2. GitHub repository settings

1. **Settings → Actions → General → Workflow permissions:** *Read repository contents and packages permissions*.
2. **Settings → Environments → production:**
   - Required reviewers: `connect4deepak`
   - Deployment branches and tags: *Selected* → add rule → **Tag** `v*`
   - Environment secret `RENDER_DEPLOY_HOOK` (step 4)
   - `HF_TOKEN_WRITE` is not used by v1; keep it for later model uploads, or delete it.
3. **Settings → Secrets and variables → Actions → Variables → New repository variable:**
   `RENDER_URL` = your Render address, for example `https://cross-dataset-nids.onrender.com` (step 4)
4. `HF_TOKEN_READ` is not needed any more (public repositories). You can delete it.
5. **Settings → Branches → Add rule for `main`** (after the first CI run): require a pull request and the status
   checks *Lint, tests, gate and promotion checks* and *Security scans*.

## 3. First release (creates the image)

The first tag, `v1.0.0`, failed the Trivy scan (vulnerable libraries bundled inside pip, and one Debian package
with a fix available). That is the pipeline doing its job: the image was never pushed. The fix is released as
`v1.0.1` (GitHub → Releases → Draft a new release → tag `v1.0.1` on `main` → Publish), or:

```bash
git tag v1.0.1
git push origin v1.0.1
```

The **build** job pushes `ghcr.io/connect4deepak/cross-dataset-nids:v1.0.1`. The **deploy** job then waits for
your approval. Do **not** approve yet: do steps 4 and 5 first.

## 4. Make the image public and create the Render service

1. GitHub → your profile → **Packages → cross-dataset-nids → Package settings → Change visibility → Public**
   (Render can then pull it without a registry credential).
2. [render.com](https://render.com) → sign up with GitHub → **New → Web Service → Existing image**
   - Image URL: `ghcr.io/connect4deepak/cross-dataset-nids:v1.0.1`
   - Name: `cross-dataset-nids` · Region: Frankfurt (EU) · Instance type: **Free**
   - Advanced → Health check path: `/health`
   - No environment variables are needed (Render sets `PORT`; the image reads it).
3. When it is live, copy its URL into the GitHub variable `RENDER_URL` (step 2.3).
4. Render service → **Settings → Deploy hook → Copy** → GitHub `production` environment secret
   `RENDER_DEPLOY_HOOK`.

## 5. Approve the first deployment

GitHub → Actions → the running **Release** → **Review deployments → production → Approve and deploy**.
The job asks Render to deploy the exact image digest, waits for `/health` to report the new version, and runs the
gate check against the live API.

## 6. Monitor

**Actions → Monitor → Run workflow** once by hand to check it. After that it runs every day at 06:17 UTC.

## Free tier notes

- Free Render instances sleep when idle; the first request can take about a minute. Open the page before a demo.
- Memory: the smoke test fails the release if the container uses more than 480 MB.
