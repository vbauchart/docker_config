FROM debian:trixie-slim

RUN apt update && \
    apt install -y transmission-daemon perl && \
    apt clean && \
    rm -rf /var/lib/apt/lists/*

COPY clean_orphans.pl /usr/bin/
RUN chmod 755 /usr/bin/clean_orphans.pl

RUN groupadd -g 2000 torrent && \
    useradd -u "2000" -g 2000 torrent

USER torrent

CMD transmission-daemon -f -g /etc/transmission-daemon
