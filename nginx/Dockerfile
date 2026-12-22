FROM debian:trixie-slim

RUN apt update && \
    apt install -y nginx libnginx-mod-http-fancyindex git && \
    apt clean && \
    rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/Naereen/Nginx-Fancyindex-Theme.git fancy-theme && \
    mv fancy-theme/Nginx-Fancyindex /var/www/theme && \
    rm -rf fancy-theme

COPY default /etc/nginx/sites-enabled/
COPY limit_conn.conf /etc/nginx/conf.d/

RUN sed -i '/user .*;/d' /etc/nginx/nginx.conf \
    && sed -i 's,/run/nginx.pid,/tmp/nginx.pid,' /etc/nginx/nginx.conf \
    && ln -sf /dev/stdout /var/log/nginx/access.log \
    && ln -sf /dev/stderr /var/log/nginx/error.log 

RUN groupadd -g 2000 nginx && \
    useradd -u "2000" -g 2000 nginx

USER nginx

CMD nginx -g 'daemon off;'
