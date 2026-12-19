FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine

# Rendered by the base image's entrypoint (envsubst) into /etc/nginx/conf.d/default.conf.
ENV DXFORGE_API_URL=http://host.docker.internal:8000 \
    UI_MAX_UPLOAD=100m
COPY docker/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080
