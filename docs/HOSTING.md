# Public hosting: no PC, public DNS, reachable from any network

## Why not "just GitHub"?
The PSP needs two things on the internet, all the time:
1. **A DNS server on UDP port 53** at a fixed public IP. You type this IP into the PSP.
2. **An HTTP/HTTPS server on ports 80/443** at the same IP, answering for the Sony hostnames.

GitHub can't provide either one:
- **GitHub Pages** only serves static files over HTTPS on github.io. It has no DNS and no dynamic API (sessions, cart, wallet), and it can't answer for Sony hostnames.
- **GitHub Actions** jobs are temporary (6 h max) and accept no inbound connections.
- **Codespaces** also accepts no inbound connections, sleeps when idle, and only forwards HTTP through a proxy, with no UDP.

The setup below is the closest thing to "running on GitHub":
- **GitHub** holds the code and runs the tests (`ci.yml`).
- **A small always-on cloud server** with a public IP runs the backend.
- **GitHub Actions** redeploys that server automatically on every push to `main` (`deploy.yml`, see step 0).

Once that's in place, you never need your PC.

## 0. Activate the GitHub workflows (one time)
The workflow files are in `contrib/github-workflows/` because the Abacus.AI GitHub App can't write to `.github/workflows/` without the extra **Workflows** permission. To activate them, use either option:
- **Option A:** on GitHub, create `.github/workflows/ci.yml` and `.github/workflows/deploy.yml` (Add file → Create new file) and paste in the contents of the two files.
- **Option B:** grant the App **Workflows: Read and write** at https://github.com/apps/abacusai/installations/select_target and ask the agent to move them.

## 1. Get a server with a public IPv4 address
Any Ubuntu 22.04/24.04 or Debian 12 VM works. 1 vCPU and 512 MB–1 GB RAM is enough.

| Provider | Cost | Notes |
|---|---|---|
| Oracle Cloud "Always Free" (Ampere or AMD micro) | Free | Needs a card to verify. Open the ports in **both** the VCN *Security List* and the instance's iptables. |
| Hetzner, DigitalOcean, Vultr, Linode, … | ~$4–6/month | Simplest option. |

Some providers or networks block inbound port 53. Check before you pay.

In the provider's firewall or security group, allow inbound **UDP 53, TCP 53, TCP 80, TCP 443**, and SSH (TCP 22).

## 2. Bootstrap it (one time)
SSH into the server, then run:
```bash
curl -fsSL https://raw.githubusercontent.com/theretrogeekyt-dev/psp-custom-store-backend/main/scripts/server-setup.sh -o server-setup.sh
sudo bash server-setup.sh            # or: sudo bash server-setup.sh <PUBLIC_IP>
```

The script is safe to re-run. It:
- installs Python and git, creates the `pspstore` user, and clones the repo to `/opt/pspstore`;
- creates the venv;
- writes `.env` with `PSP_SERVER_IP=<public IP>`;
- generates the certificates;
- frees port 53 by turning off the systemd-resolved stub listener;
- opens ufw if it's active;
- installs and starts the `pspstore` systemd service.

At the end it prints the DNS IP to put into the PSP.

Test it from **any** network, for example your phone on mobile data:
```bash
nslookup fj00.psp.update.playstation.org <PUBLIC_IP>     # must answer <PUBLIC_IP>
curl http://<PUBLIC_IP>/networktest/trial.txt -H "Host: fj00.psp.update.playstation.org"
```

## 3. Turn on auto-deploy from GitHub (optional but recommended)
On the server, create a deploy user and let it run the update script with sudo:
```bash
sudo adduser --disabled-password --gecos "" deploy
sudo mkdir -p /home/deploy/.ssh && sudo nano /home/deploy/.ssh/authorized_keys   # paste a NEW public key
sudo chown -R deploy:deploy /home/deploy/.ssh && sudo chmod 600 /home/deploy/.ssh/authorized_keys
echo 'deploy ALL=(root) NOPASSWD: /opt/pspstore/scripts/server-update.sh' | sudo tee /etc/sudoers.d/pspstore-deploy
```

In GitHub, go to **repo → Settings → Secrets and variables → Actions** and add these secrets:
- `DEPLOY_HOST` = server IP
- `DEPLOY_USER` = `deploy`
- `DEPLOY_SSH_KEY` = the matching **private** key
- `DEPLOY_PORT` (optional, defaults to 22)

From then on, every push to `main` runs `scripts/server-update.sh` on the server, which pulls, installs requirements and restarts the service. You can also trigger it by hand from **Actions → Deploy to server → Run workflow**. If the secrets aren't set, the workflow just skips with a notice.

## 4. PSP settings (any Wi-Fi network)
Go to **Settings → Network Settings → Infrastructure Mode** and edit the connection:
- Address Settings: **Custom**
- IP: Automatic
- DNS: **Manual**
- Primary DNS = `<PUBLIC_IP>`
- Secondary DNS = `0.0.0.0`

Then run **Test Connection** and open the **PlayStation Store** icon. Because the DNS server is public, this works on home Wi-Fi, a friend's Wi-Fi, or a phone hotspot. You only need to repeat the DNS step for each saved connection.

## Security of a public DNS server
An open resolver on the internet can be abused for DDoS reflection. The DNS server includes these protections, all set in `.env`:

| Setting | Default | Effect |
|---|---|---|
| `DNS_RATE_QPS` / `DNS_RATE_BURST` | 20 / 60 | Per-client-IP token bucket. Packets over the limit are silently dropped. |
| (always on) | – | `ANY` queries are refused. UDP answers over 512 bytes return TC unless the client uses EDNS. |
| `DNS_FORWARD_MODE` | `all` | `sony-only` answers Sony zones and refuses everything else. It's the safest option, but then the PSP can't resolve other sites. Fine for Store-only use. |
| `DNS_ALLOWED_CLIENTS` | empty | Comma-separated CIDRs allowed to use forwarding. Sony zones are always answered. Use this if your networks' public IPs are known. |

If your provider complains about open-resolver traffic, set `DNS_FORWARD_MODE=sony-only`.

## What still applies
The TLS limitation in [TLS.md](TLS.md) doesn't change with hosting. On official firmware, the native Store's HTTPS steps (sign-in, store API, DRM) are expected to be rejected because the PSP only trusts Sony's built-in certificate roots. Public hosting fixes reachability, not certificate trust.
