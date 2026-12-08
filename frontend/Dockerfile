FROM nginx:1.27-alpine

# Backend address for the /api/ proxy; overridden per environment (Helm values).
ENV API_UPSTREAM=http://localhost:8000

COPY default.conf.template /etc/nginx/templates/default.conf.template
COPY index.html app.js style.css /usr/share/nginx/html/

EXPOSE 80
