# AgroPulse-AI Multi-Stage Frontend SPA Container
FROM node:22-alpine AS builder

WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --ignore-scripts

COPY frontend/ ./
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN npm run build

FROM nginx:1.27-alpine

RUN rm -f /etc/nginx/conf.d/default.conf
COPY --from=builder /app/frontend/dist /var/www/agropulse/dist

EXPOSE 80 443
