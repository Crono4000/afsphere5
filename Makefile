SHELL := /bin/sh
.DEFAULT_GOAL := help
.NOTPARALLEL:
DOMAIN ?= localhost
PYTHON ?= python3
DB_HOST ?= localhost
DB_USER ?= pizzamozzarella
DB_NAME ?= afsphere

.PHONY: help run format install-deps install install-project install-config install-service nginx-http nginx-https certificate start restart status

help:
	@echo "make install-deps                  Install Debian packages"
	@echo "make install                       Copy application and install service"
	@echo "make nginx-http DOMAIN=example.com  Enable HTTP"
	@echo "make certificate DOMAIN=example.com Generate self-signed HTTPS certificate"
	@echo "make nginx-https DOMAIN=example.com Enable HTTPS"
	@echo "make start / restart / status       Manage the service"
	@echo "Edit /etc/afsphere/afsphere.env before starting the service."

run:
	$(PYTHON) -m flask --app afsphere.FlaskApp run

# Destructive database reset, only when explicitly invoked.
format:
	psql -h "$(DB_HOST)" -U "$(DB_USER)" -d "$(DB_NAME)" -f psql/format.sql

install-deps:
	apt-get update
	apt-get install -y python3 python3-venv python3-pip nginx openssl rsync postgresql-client

install: install-project install-config install-service

install-project:
	id -u afsphere >/dev/null 2>&1 || useradd --system --user-group --home-dir /opt/afsphere --shell /usr/sbin/nologin afsphere
	install -d -m 755 /opt/afsphere
	rsync -a --exclude='__pycache__/' --exclude='*.pyc' --chmod=D755,F644 afsphere/ /opt/afsphere/afsphere/
	install -m 644 requirements.txt /opt/afsphere/requirements.txt
	install -d -m 755 /opt/afsphere/psql
	rsync -a --chmod=D755,F644 psql/ /opt/afsphere/psql/
	$(PYTHON) -m venv /opt/afsphere/.venv
	/opt/afsphere/.venv/bin/pip install -r /opt/afsphere/requirements.txt

install-config:
	install -d -m 750 -o root -g afsphere /etc/afsphere
	install -m 644 deploy/gunicorn.conf.py /etc/afsphere/gunicorn.conf.py
	@test -f /etc/afsphere/afsphere.env || install -m 600 deploy/afsphere.env.example /etc/afsphere/afsphere.env

install-service:
	install -m 644 deploy/afsphere5.service /etc/systemd/system/afsphere5.service
	systemctl daemon-reload

nginx-http:
	@printf '%s' '$(DOMAIN)' | grep -Eq '^[A-Za-z0-9][A-Za-z0-9.-]*$$'
	sed 's/@DOMAIN@/$(DOMAIN)/g' deploy/nginx-http.conf > /etc/nginx/sites-available/afsphere
	ln -sfn /etc/nginx/sites-available/afsphere /etc/nginx/sites-enabled/afsphere
	nginx -t
	systemctl enable nginx
	systemctl reload-or-restart nginx

certificate:
	@printf '%s' '$(DOMAIN)' | grep -Eq '^[A-Za-z0-9][A-Za-z0-9.-]*$$'
	@test ! -e /etc/afsphere/tls/key.pem && test ! -e /etc/afsphere/tls/cert.pem || { echo "Certificate already exists; refusing to overwrite it."; exit 1; }
	install -d -m 700 /etc/afsphere/tls
	umask 077; openssl req -x509 -newkey rsa:3072 -sha256 -nodes -days 365 -keyout /etc/afsphere/tls/key.pem -out /etc/afsphere/tls/cert.pem -subj '/CN=$(DOMAIN)' -addext 'subjectAltName=DNS:$(DOMAIN)'

nginx-https:
	@printf '%s' '$(DOMAIN)' | grep -Eq '^[A-Za-z0-9][A-Za-z0-9.-]*$$'
	test -s /etc/afsphere/tls/cert.pem
	test -s /etc/afsphere/tls/key.pem
	sed 's/@DOMAIN@/$(DOMAIN)/g' deploy/nginx-https.conf > /etc/nginx/sites-available/afsphere
	ln -sfn /etc/nginx/sites-available/afsphere /etc/nginx/sites-enabled/afsphere
	nginx -t
	systemctl enable nginx
	systemctl reload-or-restart nginx

start:
	systemctl enable --now afsphere5

restart:
	systemctl restart afsphere5

status:
	systemctl status afsphere5 --no-pager
