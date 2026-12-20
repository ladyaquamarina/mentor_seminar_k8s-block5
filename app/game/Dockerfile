# Сборка игрового образа.
#
# Перед сборкой склонируйте статику игры рядом с этим файлом:
#
#   git clone https://github.com/gabrielecirulli/2048.git
#
# (каталог 2048/ появится рядом с Dockerfile; если игра уже
# скачивалась на docker-лабе, можно просто скопировать её сюда)

FROM nginx:1.27-alpine

COPY 2048/ /usr/share/nginx/html/

EXPOSE 80
