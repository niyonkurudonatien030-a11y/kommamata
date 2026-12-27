#!/bin/bash
# Install or update AmataShield on an Ubuntu 24.04 Oracle server.
# From the unzipped project folder:   sudo bash deploy/oracle/setup.sh YOUR-DOMAIN YOUR-EMAIL
# Running it again updates the code. It never overwrites your data or your settings file.
set -euo pipefail

DOMAIN=${1:-}
EMAIL=${2:-}
[[ $EUID -eq 0 ]] || { echo "Run with sudo."; exit 1; }
[[ $DOMAIN =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ && $EMAIL == *@* ]] || { echo "Usage: sudo bash deploy/oracle/setup.sh your-domain your-email"; exit 1; }
SRC=$(cd "$(dirname "$0")/../.." && pwd)
APP=/opt/amatashield/app
DATA=/var/lib/amatashield
ENV_FILE=/etc/amatashield/amata.env
[[ -f $SRC/run.py && -f $SRC/requirements.txt ]] || { echo "Project files not found in $SRC"; exit 1; }
[[ $SRC != "$APP" ]] || { echo "Run this from your unzipped upload, not from $APP"; exit 1; }

echo "== Packages"
apt-get update -q
DEBIAN_FRONTEND=noninteractive apt-get install -y -q python3-venv nginx rsync sqlite3 unzip openssl unattended-upgrades
id amata >/dev/null 2>&1 || useradd --system --home /opt/amatashield --shell /usr/sbin/nologin amata
install -d -m 755 /opt/amatashield "$APP" /etc/amatashield
install -d -o amata -g amata -m 750 "$DATA"
install -d -o amata -g amata -m 700 /var/backups/amatashield

# An update backs up first, with the version that is already running
if [[ -f $DATA/amatashield.db && -f /etc/systemd/system/amatashield-backup.service ]]; then
  echo "== Backup before update"
  systemctl start amatashield-backup.service
fi

echo "== Code"
rsync -a --delete --exclude .env --exclude /data --exclude /backups --exclude /venv --exclude /.venv \
  --exclude __pycache__ --exclude .git "$SRC/" "$APP/"
chown -R root:amata "$APP"
chmod -R u=rwX,g=rX,o= "$APP"
[[ -x /opt/amatashield/venv/bin/python ]] || python3 -m venv /opt/amatashield/venv
/opt/amatashield/venv/bin/pip install -q --upgrade pip
/opt/amatashield/venv/bin/pip install -q -r "$APP/requirements.txt"
chmod -R a+rX /opt/amatashield/venv

if [[ ! -f $ENV_FILE ]]; then
  echo "== First install: owner staff account"
  read -rp "Staff username: " OWNER
  echo "Password: 12+ characters with a-z, A-Z, 0-9 and one of - _ ! @ # %"
  read -rsp "Staff password: " PASS; echo
  [[ $OWNER =~ ^[A-Za-z0-9_.]{3,}$ ]] || { echo "Username: 3+ letters or digits."; exit 1; }
  [[ ${#PASS} -ge 12 && $PASS =~ [a-z] && $PASS =~ [A-Z] && $PASS =~ [0-9] && $PASS =~ [-_!@#%] \
     && $PASS =~ ^[A-Za-z0-9_!@#%-]+$ ]] || { echo "Password does not follow the rule above."; exit 1; }
  umask 027
  {
    echo "DATA_DIR=$DATA"
    echo "STORAGE_PERSISTENT=1"
    echo "TRUST_PROXY=1"
    echo "SESSION_COOKIE_SECURE=1"
    echo "PUBLIC_URL=https://$DOMAIN"
    echo "LOAD_SAMPLE_DATA=0"
    echo "DEMO_DATA=0"
    echo "MAX_UPLOAD_MB=8"
    echo "STAFF_OWNER_USERNAME=$OWNER"
    echo "STAFF_OWNER_PASSWORD=$PASS"
    # A copied secret.key must stay in use, so only a new installation gets a new key
    [[ -f $DATA/secret.key ]] || echo "SECRET_KEY=$(openssl rand -hex 32)"
  } > "$ENV_FILE"
  umask 022
fi
chown root:amata "$ENV_FILE"
chmod 640 "$ENV_FILE"
chown -R amata:amata "$DATA"
chmod -R u=rwX,g=rX,o= "$DATA"

echo "== Services"
install -m 644 "$APP"/deploy/oracle/amatashield.service "$APP"/deploy/oracle/amatashield-backup.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable amatashield amatashield-backup.timer
systemctl restart amatashield amatashield-backup.timer

echo "== Nginx and firewall"
# Keep the file that Certbot has already edited for this domain
SITE=/etc/nginx/sites-available/amatashield
if ! grep -qsF "server_name $DOMAIN;" "$SITE"; then
  sed "s/__DOMAIN__/$DOMAIN/" "$APP/deploy/oracle/nginx.conf" > "$SITE"
fi
ln -sfn "$SITE" /etc/nginx/sites-enabled/amatashield
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload-or-restart nginx
for p in 80 443; do
  iptables -C INPUT -p tcp --dport $p -j ACCEPT 2>/dev/null || iptables -I INPUT -p tcp --dport $p -j ACCEPT
done
command -v netfilter-persistent >/dev/null && netfilter-persistent save

echo "== HTTPS"
command -v certbot >/dev/null || { snap install --classic certbot && ln -sfn /snap/bin/certbot /usr/bin/certbot; }
certbot --nginx -d "$DOMAIN" --redirect -m "$EMAIL" --agree-tos --no-eff-email -n --keep-until-expiring \
  || echo "HTTPS not ready: check that $DOMAIN points to this server and ports 80/443 are open, then run this script again."

sleep 3
curl -s http://127.0.0.1:8000/api/health; echo
echo "Done. Sign in at https://$DOMAIN/staff.html, then remove STAFF_OWNER_PASSWORD from $ENV_FILE"
echo "and run: sudo systemctl restart amatashield"
