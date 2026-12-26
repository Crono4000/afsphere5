# Debian installation

Run from the project directory on Debian. Python 3.10 or newer is required.
The afsphere5 service runs as root using /usr/bin/gunicorn.
Dependencies are installed system-wide through apt with make install-deps.
make install assumes these dependencies are already available.
PostgreSQL must already be configured and the application schema initialized.

```sh
sudo make install-deps
sudo make install
sudo nano /etc/afsphere/afsphere.env
```

Set DATABASE_URL to the real PostgreSQL URL. The environment file is read by
systemd and is preserved on subsequent installations.

For HTTP:

```sh
sudo make nginx-http DOMAIN=example.com
sudo make start
```

For HTTPS:

```sh
sudo make certificate DOMAIN=example.com
sudo make nginx-https DOMAIN=example.com
```

Set SESSION_COOKIE_SECURE=true in /etc/afsphere/afsphere.env for HTTPS, then run
`sudo make restart`. Use false when switching back to HTTP.

The certificate is self-signed, valid for 365 days and intended for the DNS name
passed in DOMAIN. Browsers require explicit trust. You can instead place your
CA-issued certificate chain in /etc/afsphere/tls/cert.pem and its private key in
/etc/afsphere/tls/key.pem. Certificate generation refuses to overwrite files.

Application files go to /opt/afsphere, Gunicorn configuration to /etc/afsphere,
the unit to /etc/systemd/system/afsphere5.service, and the selected Nginx site to
/etc/nginx/sites-available/afsphere with a link in sites-enabled. HTTP and HTTPS
are alternative configurations for the same site. Nginx verifies configuration
before reload. Existing unrelated sites are kept.

The Nginx upload limit is 100 MB. File content is currently loaded into memory
by the application. Gunicorn listens on 127.0.0.1:8000 and uses one synchronous
worker because the application's access counters and blacklist live in memory.
Those counters reset on restart.

```sh
sudo make status
sudo journalctl -u afsphere5 -f
sudo make install
sudo make restart
```

`make format` explicitly deletes and recreates the public database schema.
Installation does not invoke that target.

The proxy configuration follows the Gunicorn deployment documentation:
https://gunicorn.org/deploy/
