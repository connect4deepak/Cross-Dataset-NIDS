# One-time setup

This guide sets up the GitHub pipeline and the Render web service. **To run the demo on your own computer you do not need
any of this:** follow [Run it with Docker](../README.md#run-it-with-docker) in the README. The design is explained in
[HLD.md](HLD.md).

Never paste a token into code, a notebook or a chat. Only into the GitHub, Hugging Face or Render secret boxes.

| Step | Where | Result |
|---|---|---|
| [1](#1-hugging-face-done) | Hugging Face | Model and data are public (done) |
| [2](#2-make-the-image-public) | GitHub Packages | Render can pull the image |
| [3](#3-create-the-render-service) | Render | A web address and a deploy hook |
| [4](#4-github-repository-settings) | GitHub settings | The pipeline can deploy, with your approval |
| [5](#5-make-a-release) | GitHub Actions | A new image is built, checked and deployed |
| [6](#6-daily-monitor) | GitHub Actions | A daily check of the live service |

## 1. Hugging Face (done)

| Repository | Visibility | Tag |
|---|---|---|
| `connect4deepak/nids-model-registry` (model) | public | `v1.0.0` |
| `connect4deepak/nids-replay` (dataset) | public | `v1.0.0` |

Both are public, so the pipeline and the app need **no** Hugging Face token to download them. `v1.0.0` is the version of
the **model and data**. The **application** has its own version, for example `v1.0.2`.

## 2. Make the image public

GitHub → your profile → **Packages → cross-dataset-nids → Package settings → Change visibility → Public**.
Render and Docker users can then pull it without a password.

## 3. Create the Render service

1. [render.com](https://render.com) → sign up with GitHub → **New → Web Service → Existing image**
   - Image URL: `ghcr.io/connect4deepak/cross-dataset-nids:v1.0.2`
   - Name: `cross-dataset-nids` · Region: Frankfurt (EU) · Instance type: **Free**
   - Advanced → Health check path: `/health`
   - No environment variables are needed (Render sets `PORT`; the image reads it).
2. Wait until Render shows the service as live, then open its address followed by `/health`. It should answer
   `"status":"ok"`.
3. Copy two values for step 4: the service **address**, and the **deploy hook** (Render service → **Settings → Deploy
   hook**). Treat the deploy hook like a password.

## 4. GitHub repository settings

1. **Settings → Actions → General → Workflow permissions:** *Read repository contents and packages permissions*.
2. **Settings → Environments → production:**
   - Required reviewers: `connect4deepak`
   - Deployment branches and tags: *Selected* → add rule → **Tag** `v*`
   - Environment secret `RENDER_DEPLOY_HOOK` = the deploy hook from step 3
3. **Settings → Secrets and variables → Actions → Variables → New repository variable:**
   `RENDER_URL` = the exact address Render shows for the service, starting with `https://` and with no `/` at the end
4. **Protect `main`** (Settings → Rules → Rulesets, or Branches): target the `main` branch, require a pull request and
   the status checks *Lint, tests, gate and promotion checks* and *Security scans (Bandit, pip-audit, Gitleaks)*.

No Hugging Face token is needed. If `HF_TOKEN_READ` or `HF_TOKEN_WRITE` still exist as secrets, you can delete them.

## 5. Make a release

Use a **new** version number each time. Reusing one, such as `v1.0.2`, would replace the image already published under
that name.

```bash
git checkout main
git pull
git tag v1.0.3
git push origin v1.0.3
```

Then follow it in **GitHub → Actions → Release**:

1. **Checks:** the full CI runs again.
2. **Build:** builds the image, scans it with Trivy, runs a smoke test and pushes it to GHCR.
3. **Approve:** **Review deployments → production → Approve and deploy**.
4. **Deploy:** asks Render to run that exact image, waits for `/health` to report the new version, then runs the gate
   check against the live API. The job stops after 30 minutes at most.

**If the build is blocked by Trivy,** that is the pipeline doing its job. The first release, `v1.0.0`, was stopped this
way because of vulnerable libraries bundled inside pip and one Debian package. The Dockerfile now applies Debian security
updates and removes pip from the image.

**If the live check gets no answer:**

| Check | Where |
|---|---|
| Is the service live, or did the last deploy fail? | Render service → **Events** and **Logs** |
| Does `RENDER_URL` match the address shown by Render exactly? | GitHub → Settings → Secrets and variables → Actions → Variables |
| Does the deploy hook belong to the same Render service? | Render service → **Settings → Deploy hook** |
| Is the image public? | Step 2 |

## 6. Daily monitor

**Actions → Monitor → Run workflow** once by hand to check it. After that it runs every day at 06:17 UTC, and opens a
GitHub issue if the live service or the drift gate check fails.

## Free tier notes

- Free Render instances sleep when idle; the first request can take a minute or more. Open the page before a demo.
- For a presentation, use the local Docker image instead, so the demo does not depend on the internet.
- Memory: the smoke test fails the release if the container uses more than 480 MB.
