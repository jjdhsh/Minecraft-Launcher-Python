
import argparse, json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

MSA_DEVICE_CODE_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/devicecode"
MSA_TOKEN_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
XBL_AUTH_URL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_AUTH_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
MC_LOGIN_URL = "https://api.minecraftservices.com/authentication/login_with_xbox"
MC_ENTITLEMENTS_URL = "https://api.minecraftservices.com/entitlements/mcstore"
MC_PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"
MOJANG_USER_URL = "https://api.mojang.com/users/profiles/minecraft/{}"

def http_json(url, payload=None, headers=None, form=None):
    req_headers = {"Accept": "application/json"}
    if headers: req_headers.update(headers)
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        req_headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} from {url}: {exc.read().decode('utf-8', errors='replace')}") from exc

def get_self_profile(mc_access_token):
    req = urllib.request.Request(MC_PROFILE_URL, headers={"Authorization": f"Bearer {mc_access_token}", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return {"username": data["name"], "uuid": data["id"].replace("-", "")}

def get_user_by_username(username):
    clean = username.strip()
    req = urllib.request.Request(MOJANG_USER_URL.format(urllib.parse.quote(clean)), headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status == 204: raise LookupError(f"No account for '{clean}'")
            data = json.loads(resp.read().decode("utf-8"))
        return {"username": data["name"], "uuid": data["id"].replace("-", "")}
    except urllib.error.HTTPError as exc:
        if exc.code == 404: raise LookupError(f"No account for '{clean}'") from exc
        raise

def exchange_to_minecraft(msa_tok, cache_path):
    xbl = http_json(XBL_AUTH_URL, payload={"Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com", "RpsTicket": f"d={msa_tok['access_token']}"}, "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"})
    uhs = xbl["DisplayClaims"]["xui"][0]["uhs"]
    xsts = http_json(XSTS_AUTH_URL, payload={"Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl["Token"]]}, "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"})
    mc_auth = http_json(MC_LOGIN_URL, payload={"identityToken": f"XBL3.0 x={uhs};{xsts['Token']}"})
    mc_token = mc_auth["access_token"]
    ent = http_json(MC_ENTITLEMENTS_URL, headers={"Authorization": f"Bearer {mc_token}"})
    items = [e.get("name") for e in ent.get("items", [])]
    if "game_minecraft" not in items and "product_minecraft" not in items:
        raise RuntimeError(f"Missing Minecraft entitlement: {items}")
    prof = get_self_profile(mc_token)
    session = {"refresh_token": msa_tok.get("refresh_token", ""), "mc_access_token": mc_token, "expires_at": time.time() + float(mc_auth.get("expires_in", 86400)), "username": prof["username"], "uuid": prof["uuid"]}
    os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as f: json.dump(session, f, indent=2)
    return session

def authenticate_msa(client_id, cache_path):
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f: cached = json.load(f)
        if cached.get("expires_at", 0) > time.time() + 60 and cached.get("mc_access_token"):
            try:
                prof = get_self_profile(cached["mc_access_token"])
                cached.update(prof)
                return cached
            except Exception: pass
        if cached.get("refresh_token"):
            try:
                tok = http_json(MSA_TOKEN_URL, form={"client_id": client_id, "grant_type": "refresh_token", "refresh_token": cached["refresh_token"], "scope": "XboxLive.signin offline_access"})
                return exchange_to_minecraft(tok, cache_path)
            except Exception: pass
    dev = http_json(MSA_DEVICE_CODE_URL, form={"client_id": client_id, "scope": "XboxLive.signin offline_access"})
    print(dev["message"])
    interval = int(dev.get("interval", 5))
    deadline = time.time() + int(dev.get("expires_in", 900))
    while time.time() < deadline:
        time.sleep(interval)
        try:
            tok = http_json(MSA_TOKEN_URL, form={"client_id": client_id, "grant_type": "urn:ietf:params:oauth:grant-type:device_code", "device_code": dev["device_code"]})
            return exchange_to_minecraft(tok, cache_path)
        except RuntimeError as exc:
            if "authorization_pending" in str(exc): continue
            if "slow_down" in str(exc): interval += 2; continue
            raise

def build_launch_argv(args, session):
    argv = [
        args.java, f"-Xmx{args.xmx}", f"-Djava.library.path={args.natives_dir}",
        "-cp", args.classpath, "net.minecraft.client.main.Main",
        "--username", session["username"], "--version", args.version,
        "--gameDir", args.game_dir, "--assetsDir", args.assets_dir,
        "--assetIndex", args.asset_index, "--uuid", session["uuid"],
        "--accessToken", session["mc_access_token"], "--userType", "msa",
    ]
    if args.server:
        argv.extend(["--server", args.server, "--port", str(args.port)])
    if args.quick_play_server:
        argv.extend(["--quickPlayMultiplayer", args.quick_play_server])
    return argv

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--client-id", default=os.environ.get("MSA_CLIENT_ID", ""))
    p.add_argument("--cache", default=".mc_session.json")
    p.add_argument("--lookup")
    p.add_argument("--check-user")
    p.add_argument("--java", default="java")
    p.add_argument("--xmx", default="2G")
    p.add_argument("--classpath")
    p.add_argument("--version")
    p.add_argument("--game-dir")
    p.add_argument("--assets-dir")
    p.add_argument("--asset-index")
    p.add_argument("--natives-dir")
    p.add_argument("--server", default="invadedlands.net")
    p.add_argument("--port", type=int, default=25565)
    p.add_argument("--quick-play-server")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    if args.lookup:
        print(json.dumps(get_user_by_username(args.lookup), indent=2))
        return 0
    req = ["classpath", "version", "game_dir", "assets_dir", "asset_index", "natives_dir"]
    if any(not getattr(args, k) for k in req) or not args.client_id:
        print("Missing required launch args or --client-id", file=sys.stderr)
        return 2
    session = authenticate_msa(args.client_id, args.cache)
    if args.check_user:
        target = get_user_by_username(args.check_user)
        if target["uuid"] != session["uuid"]:
            print("Auth mismatch.", file=sys.stderr)
            return 3
        session["username"] = target["username"]
    argv = build_launch_argv(args, session)
    print("Launching:", " ".join("<JWT>" if i > 0 and argv[i - 1] == "--accessToken" else a for i, a in enumerate(argv)))
    return 0 if args.dry_run else subprocess.Popen(argv).wait()

if __name__ == "__main__":
    raise SystemExit(main())
