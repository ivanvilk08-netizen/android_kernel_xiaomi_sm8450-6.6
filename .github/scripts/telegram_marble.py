#!/usr/bin/env python3
"""MARBLE KERNEL Telegram publisher. Standard-library only; secrets are never logged."""
from __future__ import annotations
import argparse, datetime as dt, json, os, re, sys, urllib.error, urllib.parse, urllib.request

API_ROOT = "https://api.github.com"
CHANNEL_DEFAULT = "@MarbleKernelUpdates"
def tracked_branches(repo, token):
    names = [item.get("name", "") for item in github_get(repo, "branches?per_page=100", token)]
    numbered = []
    ports = []
    for name in names:
        match = re.fullmatch(r"work/marble(\d+)(?:[-/].*)?", name)
        if match:
            numbered.append((int(match.group(1)), name))
        if name.startswith("work/marble-6.18-port-"):
            ports.append(name)
    selected = []
    if numbered:
        selected.append(max(numbered)[1])
    if ports:
        selected.append(sorted(ports)[-1])
    return selected
CI_KEYWORDS = ("kernel build", "package validation", "diagnostic matrix", "isolated diagnostics", "bring-up", "build", "package", "audit", "test")

class NotifyError(RuntimeError):
    pass

def utc_now():
    return dt.datetime.now(dt.timezone.utc)

def iso(value):
    return value.replace(microsecond=0).isoformat().replace("+00:00", "Z")

def http_json(url, token=None):
    headers = {"Accept":"application/vnd.github+json","User-Agent":"MARBLE-KERNEL-Telegram-Automation","X-GitHub-Api-Version":"2022-11-28"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read(1000).decode("utf-8","replace")
        raise NotifyError(f"GitHub API returned HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        raise NotifyError(f"GitHub API connection failed: {exc.reason}") from None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise NotifyError("GitHub API returned invalid JSON") from None

def github_get(repo, path, token):
    return http_json(f"{API_ROOT}/repos/{repo}/{path.lstrip('/')}", token)

def telegram_call(token, method, params):
    # Never print this URL: it contains the bot token.
    url = f"https://api.telegram.org/bot{token}/{method}"
    req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode("utf-8"),
                                 headers={"User-Agent":"MARBLE-KERNEL-Automation"})
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            result = json.loads(exc.read(1000).decode("utf-8","replace"))
            description = result.get("description","Telegram API error")
        except Exception:
            description = f"HTTP {exc.code}"
        raise NotifyError(f"Telegram {method} failed: {description}") from None
    except urllib.error.URLError as exc:
        raise NotifyError(f"Telegram {method} connection failed: {exc.reason}") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise NotifyError(f"Telegram {method} returned invalid JSON") from None
    if not result.get("ok"):
        raise NotifyError(f"Telegram {method} failed: {result.get('description','unknown API error')}")
    return result.get("result")

def verify_channel(token, chat_id):
    bot = telegram_call(token,"getMe",{})
    chat = telegram_call(token,"getChat",{"chat_id":chat_id})
    if chat.get("username","").lower() != chat_id.lstrip("@").lower():
        raise NotifyError("Configured Telegram username resolved to a different channel.")
    member = telegram_call(token,"getChatMember",{"chat_id":chat["id"],"user_id":bot["id"]})
    status = member.get("status")
    can_post = status == "creator" or (status == "administrator" and member.get("can_post_messages") is True)
    if not can_post:
        raise NotifyError("Bot is not a channel administrator with Post Messages permission. No message was sent.")
    print(f"Verified Telegram channel @{chat.get('username','')} | {chat.get('title','')} | bot @{bot.get('username','')} can post.")
    return chat

def send_message(token, chat, message):
    if len(message) > 4000:
        message = message[:3970].rstrip() + "\n\n… Full details: GitHub release page."
    telegram_call(token,"sendMessage",{"chat_id":str(chat["id"]),"text":message,"disable_web_page_preview":"true"})
    print("Telegram publication sent.")

def clean_notes(body, limit=2100):
    body = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)",r"\1 — \2",body or "")
    body = body.replace(chr(96),"")
    body = re.sub(r"(?m)^\s*#{1,6}\s*","",body)
    body = re.sub(r"\n{3,}","\n\n",body).strip()
    if len(body) > limit:
        body = body[:limit].rsplit("\n",1)[0].rstrip() + "\n… (full changelog on GitHub)"
    return body

def release_message(repo,event,token):
    event_release = event.get("release") or {}
    tag = event_release.get("tag_name","")
    if not tag.lower().startswith("marble"):
        print(f"Skipping non-Marble release tag: {tag or '(missing)'}")
        return None
    release = github_get(repo,f"releases/tags/{urllib.parse.quote(tag,safe='')}",token)
    assets = release.get("assets",[])
    zip_asset = next((a for a in assets if a.get("name","").lower().endswith(".zip")),None)
    if not zip_asset or not zip_asset.get("browser_download_url"):
        raise NotifyError(f"Release {tag} has no downloadable ZIP asset; publication blocked.")
    digest = zip_asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}",digest):
        match = re.search(r"(?i)(?:sha-?256)\s*[:\x60 ]+\s*([0-9a-f]{64})",release.get("body",""))
        if match:
            digest = "sha256:" + match.group(1).lower()
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}",digest):
        raise NotifyError(f"Release {tag} has no verifiable ZIP SHA-256; publication blocked.")
    title = release.get("name") or tag
    stage = "EXPERIMENTAL / TEST" if release.get("prerelease") else "RELEASE"
    notes = clean_notes(release.get("body",""))
    return "\n".join([
        "🚀 MARBLE KERNEL — НОВЫЙ РЕЛИЗ / NEW RELEASE","",title,f"Tag: {tag}",
        "Device: POCO F5 / Redmi Note 12 Turbo (marble)",f"Channel: {stage}","",
        "📦 Скачать / Download:",zip_asset["browser_download_url"],"",
        "🔐 SHA-256:",digest.split(":",1)[1].lower(),"",
        "📝 Changelog / Изменения:",notes or "Подробности на странице релиза / See the GitHub release page.",
        "","Важно / Important: TEST означает предварительный релиз. Успешная сборка не подтверждает стабильность на устройстве.",
        "A successful build does not prove real-device stability.","",f"GitHub: {release.get('html_url','')}"
    ])

def is_marble_release_publisher(run):
    name = (run.get("name") or "").lower()
    branch = run.get("head_branch", "")
    return "publish" in name and "marble" in name and branch.startswith("work/marble")

def find_release_for_run(repo, event, token):
    run = event.get("workflow_run") or {}
    head_sha = run.get("head_sha", "")
    if not head_sha:
        raise NotifyError("Release publisher run has no head SHA; publication blocked.")
    releases = github_get(repo, "releases?per_page=50", token)
    matches = [
        release for release in releases
        if (release.get("tag_name") or "").lower().startswith("marble")
        and release.get("target_commitish") == head_sha
        and not release.get("draft")
        and release.get("published_at")
    ]
    if len(matches) != 1:
        raise NotifyError(
            f"Expected exactly one published Marble release for commit {head_sha[:12]}, "
            f"found {len(matches)}; no Telegram post was sent."
        )
    return matches[0]

def ci_message(event,repo,allow_publish=False):
    run = event.get("workflow_run") or {}
    branch = run.get("head_branch","")
    name = run.get("name","GitHub Actions")
    if not branch.startswith("work/marble"):
        print(f"Skipping CI notification for unrelated branch: {branch}")
        return None
    head_repo = (run.get("head_repository") or {}).get("full_name")
    if head_repo and head_repo.lower() != repo.lower():
        print("Skipping CI notification from a fork.")
        return None
    lower_name = name.lower()
    if "telegram" in lower_name or ("publish" in lower_name and not allow_publish):
        print(f"Skipping notification workflow: {name}")
        return None
    if not any(word in lower_name for word in CI_KEYWORDS):
        print(f"Skipping non-build workflow: {name}")
        return None
    conclusion = (run.get("conclusion") or "unknown").upper()
    icon = "✅" if conclusion == "SUCCESS" else "❌" if conclusion in ("FAILURE","CANCELLED","TIMED_OUT","ACTION_REQUIRED") else "⚠️"
    commit = (run.get("head_sha") or "")[:12]
    return "\n".join([
        f"{icon} MARBLE KERNEL — CI STATUS / СТАТУС СБОРКИ","",f"Workflow: {name}",
        f"Result: {conclusion}",f"Branch: {branch}",f"Commit: {commit or 'unknown'}","",
        "Сборка завершена. Это статус CI, а не подтверждение работы на устройстве.",
        "CI result only; this is not real-device validation.",run.get("html_url","")
    ])

def weekly_message(repo,token):
    since = utc_now() - dt.timedelta(days=7)
    since_text = iso(since)
    lines = ["📊 MARBLE KERNEL — НЕДЕЛЬНЫЙ ОТЧЁТ / WEEKLY DEVELOPMENT REPORT","",
             f"Период / Period: {since.date().isoformat()} — {utc_now().date().isoformat()}",""]
    for branch in tracked_branches(repo,token):
        query = urllib.parse.urlencode({"sha":branch,"since":since_text,"per_page":100})
        try:
            commits = github_get(repo,"commits?"+query,token)
        except NotifyError as exc:
            print(f"Weekly branch read skipped ({branch}): {exc}")
            commits = []
        lines.append(f"• {branch}: {len(commits)} recent commit(s), maximum 100 returned")
        for item in commits[:4]:
            message = (item.get("commit",{}).get("message") or "").splitlines()[0]
            lines.append(f"  - {message[:140]}")
    releases = github_get(repo,"releases?per_page=10",token)
    recent = []
    for release in releases:
        published = release.get("published_at")
        if published:
            try:
                stamp = dt.datetime.fromisoformat(published.replace("Z","+00:00"))
                if stamp >= since:
                    recent.append(release)
            except ValueError:
                pass
    lines.extend(["",f"Релизы за неделю / Releases this week: {len(recent)}"])
    for release in recent[:5]:
        lines.append(f"  - {release.get('name') or release.get('tag_name')}: {release.get('html_url')}")
    if not recent:
        lines.append("  - Новых опубликованных релизов за период нет / No published releases in this period.")
    lines.extend(["","Отчёт отражает активность GitHub, а не результаты испытаний на реальном устройстве.",
                  "This report summarizes repository activity, not real-device test results.",
                  f"Repository: https://github.com/{repo}"])
    return "\n".join(lines)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--event",required=True)
    parser.add_argument("--event-path",required=True)
    parser.add_argument("--repo",required=True)
    parser.add_argument("--action",default="")
    args = parser.parse_args()
    with open(args.event_path,"r",encoding="utf-8") as handle:
        event = json.load(handle)
    pending_ci = None
    pending_release_publish = False
    if args.event == "workflow_run":
        run = event.get("workflow_run") or {}
        pending_release_publish = is_marble_release_publisher(run) and (run.get("conclusion") == "success")
        if pending_release_publish:
            branch = run.get("head_branch", "")
            head_repo = (run.get("head_repository") or {}).get("full_name")
            if not branch.startswith("work/marble") or (head_repo and head_repo.lower() != args.repo.lower()):
                return
        else:
            pending_ci = ci_message(event, args.repo, allow_publish=is_marble_release_publisher(run))
            if pending_ci is None:
                return
    if args.event == "release":
        tag = (event.get("release") or {}).get("tag_name", "")
        if not tag.lower().startswith("marble"):
            print(f"Skipping non-Marble release tag: {tag or '(missing)'}")
            return
    token = os.environ.get("TELEGRAM_BOT_TOKEN","").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID",CHANNEL_DEFAULT).strip()
    gh_token = os.environ.get("GH_TOKEN","").strip()
    if not token:
        raise NotifyError("Missing TELEGRAM_BOT_TOKEN repository secret. No message was sent.")
    if not chat_id:
        raise NotifyError("Missing TELEGRAM_CHAT_ID configuration.")
    if not gh_token:
        raise NotifyError("Missing GitHub token. No message was sent.")
    chat = verify_channel(token,chat_id)  # Verification never sends a message.
    if args.event == "workflow_dispatch":
        if args.action == "verify_channel":
            print("Verification-only run complete. No test message was sent.")
            return
        if args.action == "weekly_digest":
            send_message(token,chat,weekly_message(args.repo,gh_token))
            return
        raise NotifyError(f"Unsupported manual action: {args.action}")
    if args.event == "release":
        message = release_message(args.repo,event,gh_token)
        if message:
            send_message(token,chat,message)
        return
    if args.event == "workflow_run":
        if pending_release_publish:
            published_release = find_release_for_run(args.repo,event,gh_token)
            message = release_message(args.repo,{"release":published_release},gh_token)
            if message:
                send_message(token,chat,message)
        elif pending_ci:
            send_message(token,chat,pending_ci)
        return
    if args.event == "schedule":
        send_message(token,chat,weekly_message(args.repo,gh_token))
        return
    print(f"No Telegram action configured for event: {args.event}")

if __name__ == "__main__":
    try:
        main()
    except NotifyError as exc:
        print(f"ERROR: {exc}",file=sys.stderr)
        sys.exit(1)
