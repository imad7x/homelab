# jellyfin-fw: owns Jellyfin's network namespace and holds its outbound firewall (card t346, owner 2026-12-11).
FROM alpine:3
RUN apk add --no-cache iptables ip6tables
COPY rules.sh /rules.sh
ENTRYPOINT ["/bin/sh", "/rules.sh"]
