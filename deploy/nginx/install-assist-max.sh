#!/bin/bash
# Установка nginx-сайта MAX-бота. Нужен sudo (пароль один раз).
set -euo pipefail
SRC=/home/deploy/AI_assistants_MAX/deploy/nginx/assist-max.mrischool.ru.conf
sudo cp "$SRC" /etc/nginx/sites-available/assist-max.mrischool.ru.conf
sudo ln -sf /etc/nginx/sites-available/assist-max.mrischool.ru.conf /etc/nginx/sites-enabled/assist-max.mrischool.ru.conf
sudo nginx -t
sudo certbot --nginx -d assist-max.mrischool.ru --non-interactive --agree-tos --redirect -m oeshevip@yandex.ru || \
  sudo certbot --nginx -d assist-max.mrischool.ru --non-interactive --agree-tos --redirect --register-unsafely-without-email
sudo nginx -t
sudo systemctl reload nginx
echo "OK: https://assist-max.mrischool.ru -> 127.0.0.1:8085"
