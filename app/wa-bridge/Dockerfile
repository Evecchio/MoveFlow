FROM node:20-slim

ENV NODE_ENV=production \
    TZ=America/Argentina/Buenos_Aires

WORKDIR /app/wa-bridge

COPY package*.json ./
RUN npm ci --omit=dev || npm install --omit=dev

COPY . .

RUN mkdir -p /app/data/wa_auth

EXPOSE 3001

CMD ["node", "index.js"]
