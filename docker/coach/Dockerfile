# The coach app: a static Rust binary (built by build.sh in a capped container) and the React page.
FROM alpine:3
RUN apk add --no-cache tzdata
COPY dist/coach /usr/local/bin/coach
COPY web/dist /app/web
USER 1000:1000
EXPOSE 8098
CMD ["/usr/local/bin/coach"]
