FROM public.ecr.aws/docker/library/node:22-alpine
WORKDIR /app

ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
ARG NEXT_PUBLIC_WS_BASE_URL=ws://localhost:8000/api
ARG NEXT_PUBLIC_CONTROL_HMAC_SECRET=local-dev-control-hmac
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL
ENV NEXT_PUBLIC_WS_BASE_URL=$NEXT_PUBLIC_WS_BASE_URL
ENV NEXT_PUBLIC_CONTROL_HMAC_SECRET=$NEXT_PUBLIC_CONTROL_HMAC_SECRET

COPY package.json package-lock.json ./
RUN npm install

COPY . .
RUN npm run build

CMD ["npm", "run", "start"]
