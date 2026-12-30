# MARBLE KERNEL Telegram automation

The workflow publishes release announcements, selected CI results, and a weekly development digest to the public channel.

- Channel: https://t.me/MarbleKernelUpdates
- Target: @MarbleKernelUpdates
- Repository: ivanvilk08-netizen/android_kernel_xiaomi_sm8450-6.6

## One-time setup

1. Create a Telegram bot with @BotFather.
2. Add the bot to @MarbleKernelUpdates as an administrator and grant Post Messages.
3. In GitHub open Settings -> Secrets and variables -> Actions -> New repository secret.
4. Add the secret named TELEGRAM_BOT_TOKEN with the bot token value.
5. Never put the token in source files, workflow YAML, commit messages, issues, or chat messages.

The channel username is configured in the workflow; no separate chat ID secret is required.

## First verification (does not publish a message)

After the PR is merged and the secret is added:

1. Open Actions -> MARBLE KERNEL Telegram automation.
2. Select Run workflow.
3. Keep the action set to verify_channel.
4. Run it.

Verification calls Telegram getMe, getChat, and getChatMember. It confirms that the username resolves to the intended channel and that this bot is an administrator with posting permission. It does not call sendMessage and does not create a test post.

If verification fails, the workflow stops without publishing.

## Automatic events

- Release published: posts a bilingual announcement for Marble releases only. It requires a ZIP asset, download URL, and SHA-256 digest. If any are missing, publication is blocked.
- Workflow completed: posts success/failure status for relevant workflows on work/marble* branches. Fork runs, unrelated workflows, and release-publishing workflows are ignored.
- Weekly schedule: every Monday at 09:00 UTC, posts repository activity from the tracked 6.6 and 6.18 branches and recent releases.
- Manual weekly digest: choosing weekly_digest publishes the same weekly report immediately.

Every publishing path verifies the channel and bot permissions immediately before sending. The workflow never treats CI success as proof of real-device stability.

## Required GitHub permissions

The workflow uses only contents: read and actions: read. It does not write to kernel source, create releases, or alter build artifacts.

## Troubleshooting

- Missing TELEGRAM_BOT_TOKEN: add the repository secret exactly as named above.
- Bot is not an administrator with Post Messages permission: promote the bot to channel administrator and enable Post Messages.
- No verifiable ZIP SHA-256: add a SHA-256 digest to the GitHub release asset metadata or release notes; no announcement is sent without it.
- A scheduled workflow runs only after this workflow is merged into the repository default branch.
