FROM node:24-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html

ENV PORT=80 \
    NGINX_RESOLVER=127.0.0.11 \
    NGINX_RESOLVER_OPTIONS="valid=10s ipv6=off" \
    BACKEND_HOST=backend:8000

EXPOSE 80

HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD wget -q --spider "http://127.0.0.1:${PORT:-80}/" || exit 1

CMD ["nginx", "-g", "daemon off;"]
