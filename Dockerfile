FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Copy all files
COPY . .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Port that the app listens on
EXPOSE 8080

# Set environment variable for port
ENV PORT=8080

# Run the server
CMD ["python3", "scripts/serve.py"]
