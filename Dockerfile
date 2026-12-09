FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 53/udp 80 443
CMD ["sh", "-c", "[ -f certs/server.crt ] || python scripts/gen_certs.py certs; python -m pspstore"]
