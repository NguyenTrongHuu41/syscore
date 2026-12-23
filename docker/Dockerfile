FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY database ./database
COPY web ./web
COPY main.py .
ENV PORT=8000
EXPOSE 8000
CMD ["python", "main.py", "--no-browser", "--host", "0.0.0.0"]
