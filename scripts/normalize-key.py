"""Repair an SSH private key pasted into a GitHub secret (CRLF, extra spaces,
newlines flattened to one line). Reads the key from $DEPLOY_SSH_KEY, writes it to argv[1]."""
import os, re, sys

raw = os.environ.get("DEPLOY_SSH_KEY", "").replace("\r", "").strip()
m = re.search(r"-----BEGIN ([A-Z ]+)-----(.*?)-----END \1-----", raw, re.S)
if not m:
    kind = "a PUBLIC key (.pub)" if raw.startswith("ssh-") else "not a complete private key"
    sys.exit(f"DEPLOYSSHKEY is {kind}. Paste the whole private key file, "
             "from -----BEGIN OPENSSH PRIVATE KEY----- to -----END OPENSSH PRIVATE KEY-----.")
body = re.sub(r"\s+", "", m.group(2))
lines = [body[i:i + 70] for i in range(0, len(body), 70)]
with open(sys.argv[1], "w") as f:
    f.write(f"-----BEGIN {m.group(1)}-----\n" + "\n".join(lines) + f"\n-----END {m.group(1)}-----\n")
os.chmod(sys.argv[1], 0o600)
