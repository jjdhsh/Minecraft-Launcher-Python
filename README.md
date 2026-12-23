# Minecraft-Launcher-Python

A personal, lightweight command-line Minecraft Java Edition launcher written in Python for Linux and ChromeOS (Crostini).

It handles Microsoft OAuth device-code authentication, Xbox Live (XBL) and XSTS token exchange, Minecraft Services JWT authentication (`login_with_xbox`), Mojang profile/username lookups, and launching legally owned copies of Minecraft Java Edition with valid session tokens (`--accessToken`, `--uuid`).

---

## Repository Contents

| File | Description |
| :--- | :--- |
| `launcher.py` | Main CLI launcher handling MSA device-code auth, XBL/XSTS/Minecraft Services token exchange, session caching, and Java process invocation. |
| `user_lookup.py` | Standalone helper script for querying Mojang player profiles and UUIDs. |
| `README.md` | Project overview, setup instructions, and usage documentation. |

---

## Requirements

- **Python 3.8+**
- **Java** (matching the Minecraft Java Edition version you are launching, e.g., Java 21 for Minecraft 1.21.4)
- A **legally owned copy of Minecraft: Java Edition** on a personal Microsoft account
- An approved **Microsoft Entra ID** App Registration **Client ID** (required by Mojang for `login_with_xbox`)

---

## Microsoft Entra ID Setup

Because this launcher uses the `/consumers/` OAuth2 device-code flow, your Azure/Microsoft Entra app registration must be configured as follows:

1. Go to the [Microsoft Entra admin center](https://entra.microsoft.com/) and navigate to **Entra ID → App registrations → New registration**.
2. Set **Supported account types** to **Personal Microsoft accounts only**.
3. Leave **Redirect URI** blank and click **Register**.
4. Copy your **Application (client) ID**.
5. Go to **Authentication** in the left sidebar → scroll to **Advanced settings** → **Allow public client flows** → toggle **Enable the following mobile and desktop flows** to **Yes** → click **Save**.
6. Submit your Client ID to Mojang for allowlist review via the [App Registration Info](https://aka.ms/AppRegInfo) form.

> **Note:** Until Mojang approves and allowlists your custom Application (client) ID, the `https://api.minecraftservices.com/authentication/login_with_xbox` endpoint will return `HTTP 403: Invalid app registration`.

---

## Usage

### 1. Set your Client ID

Export your Microsoft Entra Application (client) ID as an environment variable:

```bash
export MSA_CLIENT_ID="your-application-client-id-here"
