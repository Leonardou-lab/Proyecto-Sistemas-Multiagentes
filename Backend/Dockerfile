FROM python:3.14-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

#0.0.0.0 para que el servidor reciba peticiones de fuera del contenedor
ENV FLASK_HOST=0.0.0.0 FLASK_PORT=8585 PYTHONUNBUFFERED=1
EXPOSE 8585
CMD ["python", "city_server.py"]
