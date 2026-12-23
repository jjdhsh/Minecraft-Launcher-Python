import json
import urllib.error
import urllib.request

MC_PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"
MOJANG_USER_URL = "https://api.mojang.com/users/profiles/minecraft/{}"


def get_self_profile(mc_access_token: str) -> dict:
    req = urllib.request.Request(
        MC_PROFILE_URL,
        headers={"Authorization": f"Bearer {mc_access_token}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return {
            "username": data["name"],
            "uuid": data["id"].replace("-", ""),
        }
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Profile lookup failed ({exc.code}): {body}") from exc


def get_user_by_username(username: str) -> dict:
    url = MOJANG_USER_URL.format(username.strip())
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status == 204:
                raise LookupError(f"No Minecraft account found for '{username}'.")
            data = json.loads(resp.read().decode("utf-8"))
        return {
            "username": data["name"],
            "uuid": data["id"].replace("-", ""),
        }
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise LookupError(f"No Minecraft account found for '{username}'.") from exc
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Mojang lookup failed ({exc.code}): {body}") from exc
