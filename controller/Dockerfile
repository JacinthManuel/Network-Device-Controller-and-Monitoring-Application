FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv
COPY controller/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY proto ./proto
COPY controller/app ./app
RUN mkdir -p app/gen && touch app/gen/__init__.py \
 && python -m grpc_tools.protoc -I proto --python_out=app/gen --grpc_python_out=app/gen proto/device.proto \
 && sed -i 's/^import device_pb2 as/from . import device_pb2 as/' app/gen/device_pb2_grpc.py
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
