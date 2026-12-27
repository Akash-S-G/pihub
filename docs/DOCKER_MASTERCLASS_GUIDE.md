# Docker & Containerization Masterclass — PIHUB Architecture

This document provides a comprehensive technical guide to **Docker, Containerization, Docker Compose, and Multi-Stage Builds**, detailing exactly how Docker is used across the **PIHUB** distributed edge-node microservices architecture, complete with an exhaustive CLI command reference.

---

## Part 1: Conceptual Foundations of Docker

### What is Docker?
**Docker** is an open-source containerization platform that packages application source code, system dependencies, configuration files, and Python runtimes into a standalone, executable unit called a **Container**.

```mermaid
graph TD
    subgraph "Virtual Machines (Traditional)"
        HostOS1[Host Linux OS] --> Hypervisor[Hypervisor e.g. ESXi / KVM]
        Hypervisor --> GuestOS1[Guest OS 1 Linux / 2GB RAM]
        Hypervisor --> GuestOS2[Guest OS 2 Ubuntu / 4GB RAM]
        GuestOS1 --> App1[App 1]
        GuestOS2 --> App2[App 2]
    end

    subgraph "Docker Containers (PIHUB Ecosystem)"
        HostOS2[Host Linux OS / Kernel] --> DockerEngine[Docker Engine]
        DockerEngine --> Container1["Gateway Container (FastAPI)"]
        DockerEngine --> Container2["Inference Container (Ollama/PyTorch)"]
        DockerEngine --> Container3["Qdrant Container (Rust DB)"]
    end
```

### Docker vs. Virtual Machines (VMs)

| Feature | Virtual Machines (VMs) | Docker Containers (PIHUB) |
| :--- | :--- | :--- |
| **Architecture** | Hypervises a complete Guest OS per VM | **Shares the Host Linux Kernel** via `namespaces` & `cgroups` |
| **Startup Time** | Slow (30 seconds to minutes) | **Instant (Milliseconds to seconds)** |
| **Memory Footprint** | Heavy (Gigabytes of RAM per Guest OS) | **Lightweight (Megabytes of RAM overhead)** |
| **Performance** | Virtualized hardware overhead | **Native bare-metal speed** |
| **Isolation** | Hardware-level isolation | **Kernel-level process & network isolation** |

---

### Core Docker Terminology

* **Dockerfile**: A text blueprint containing line-by-line instructions (`FROM`, `RUN`, `COPY`, `EXPOSE`, `CMD`) to build an automated container image.
* **Image**: A read-only, immutable template (built from a Dockerfile) containing application code and libraries.
* **Container**: A running, isolated instance of an image.
* **Docker Compose**: A tool for defining and running multi-container Docker applications via a single YAML file (`docker-compose.yml`).
* **Volume**: Persistent or network-attached storage (`NFS`) mounted into a container filesystem to persist data across container restarts.
* **Bridge Network**: An isolated virtual network enabling containers on the same host to talk to each other using service names (`http://qdrant:6333`) via Docker's embedded DNS server.

---

## Part 2: How Docker is Used in PIHUB

In PIHUB, Docker is the foundation that enables **100% reproducible deployments** across two distinct hardware profiles: a powerful Ubuntu AI server and a low-RAM Raspberry Pi edge node.

```mermaid
flowchart TD
    subgraph "Main Server Compute Profile (docker-compose.server.yml)"
        Qdrant[qdrant/qdrant:v1.13.4<br/>• Rust Vector DB :6333]
        CP[pihub-content-pipeline<br/>• python:3.11-slim :8001]
        Inf[pihub-inference-service<br/>• Multi-stage llama.cpp + Python :8010]
    end

    subgraph "Raspberry Pi Edge Profile (docker-compose.pi.yml)"
        Gw[pihub-gateway<br/>• FastAPI Router :8000]
        Nginx[pihub-nginx<br/>• nginx:1.27-alpine :80]
        PS[pihub-pack-service<br/>• Textbooks & Packs :8030]
        Exp[pihub-experiment-service<br/>• PhET Sims :8040]
        Node[pihub-node<br/>• SQLite Core Node :8020]
    end

    Gw -- "Docker DNS / mDNS" --> CP
    Gw -- "Docker DNS / mDNS" --> Inf
    PS -- "Docker NFS Volume Driver" --> SharedNFS[/shared NFS Mount]
```

---

### 1. Multi-Stage Docker Builds (`inference-service/Dockerfile`)

To keep production images small and fast, PIHUB uses **Multi-Stage Docker Builds**. 

In `backend/inference-service/Dockerfile`:
```dockerfile
# STAGE 1: Build C++ llama-server binary
FROM python:3.11-slim AS llama-builder
RUN apt-get update && apt-get install -y cmake git build-essential ninja-build
WORKDIR /opt
RUN git clone --depth 1 https://github.com/ggerganov/llama.cpp.git
WORKDIR /opt/llama.cpp
RUN cmake -B build -DLLAMA_BUILD_SERVER=ON -DCMAKE_BUILD_TYPE=Release && \
    cmake --build build --target llama-server -j2

# STAGE 2: Minimal Production Image
FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y curl libgomp1 && rm -rf /var/lib/apt/lists/*
# Copy ONLY the compiled binaries from Stage 1 (Dropping gcc, cmake, git)
COPY --from=llama-builder /opt/llama.cpp/build/bin/ /opt/llama.cpp/build/bin/
COPY --from=llama-builder /opt/llama.cpp/build/src/ /opt/llama.cpp/build/src/
COPY inference-service/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY shared /app/shared
COPY inference-service/app /app/app
EXPOSE 8010
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8010"]
```

#### Why Multi-Stage Builds Matter:
* **Size Reduction**: Stage 1 includes heavy build compilers (`gcc`, `cmake`, `ninja-build`) totaling 1.5GB. Stage 2 copies **only** the resulting binary executable, keeping the final production image under **300MB**.
* **Security Hardening**: Build tools and compiler toolchains are stripped from the final image, preventing attackers from compiling malicious C-exploits inside the running container.

---

### 2. Environment Variables & Production Flags (`Dockerfile`)

All PIHUB Python Dockerfiles enforce production environment flags:
```dockerfile
ENV PYTHONDONTWRITEBYTECODE=1 \ # Disables .pyc bytecode compilation to save disk I/O
    PYTHONUNBUFFERED=1 \        # Disables stdout/stderr buffering for real-time docker logs
    PIP_NO_CACHE_DIR=1 \         # Disables pip cache download saving image layer space
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app
```

---

### 3. Distributed Docker Compose Profiles

PIHUB uses two targeted `docker-compose` deployment profiles:

#### Main Server Profile (`docker-compose.server.yml`)
Runs heavy AI containers on `akash-ubuntu.local`:
```bash
docker compose -f docker-compose.server.yml up -d
```
* `qdrant` (Port `6333`): Native Rust vector DB container.
* `content-pipeline` (Port `8001`): Heavy text chunking & sentence-transformer embedding container.
* `inference-service` (Port `8010`): Local LLM inference wrapper.

#### Raspberry Pi Profile (`docker-compose.pi.yml`)
Runs edge containers on `pi.local`:
```bash
docker compose -f docker-compose.pi.yml up -d
```
* `gateway` (Port `8000`), `nginx` (Port `80`), `pack-service` (Port `8030`), `experiment-service` (Port `8040`), `pihub` (Port `8020`).
* Mounts server directories over local network using Docker's native **NFS Volume Driver**.

---

## Part 3: Exhaustive Docker & Docker Compose Command Reference

### 1. Docker Compose Management Commands (PIHUB Workflows)

```bash
# Start Main Server AI services in background (detached mode)
docker compose -f docker-compose.server.yml up -d

# Start Raspberry Pi Edge services
docker compose -f docker-compose.pi.yml up -d

# Rebuild container images without using cached layers (force fresh build)
docker compose -f docker-compose.server.yml build --no-cache

# Stop and remove running containers, networks, and volumes
docker compose -f docker-compose.server.yml down

# View real-time aggregated container logs
docker compose -f docker-compose.server.yml logs -f

# View logs for a specific service (e.g. inference-service)
docker compose -f docker-compose.server.yml logs -f inference-service

# Check status of running docker compose containers
docker compose -f docker-compose.server.yml ps
```

---

### 2. Container Execution & Debugging Commands

```bash
# List all actively running Docker containers
docker ps

# List ALL containers (including stopped/exited containers)
docker ps -a

# Execute an interactive bash terminal inside a running container
docker exec -it pihub-gateway /bin/bash

# Inspect live container CPU, RAM, and network bandwidth usage
docker stats

# View live process list running inside a container
docker top pihub-inference-service

# Display low-level JSON configuration details of a container
docker inspect pihub-qdrant

# Follow live container logs directly
docker logs -f --tail 100 pihub-content-pipeline
```

---

### 3. Image & Layer Management Commands

```bash
# Build a Docker image manually from a local Dockerfile
docker build -t pihub-gateway:latest -f gateway/Dockerfile .

# List all downloaded and built Docker images
docker images

# Delete a specific Docker image by tag or ID
docker rmi pihub-gateway:latest

# Tag an image for a remote Docker registry
docker tag pihub-gateway:latest registry.pihub.org/gateway:v1.0

# Push image to remote registry
docker push registry.pihub.org/gateway:v1.0

# Pull latest official base image
docker pull python:3.11-slim
```

---

### 4. Cleanup & System Maintenance Commands

```bash
# Remove all stopped containers, unused networks, and dangling build images
docker system prune -f

# Remove EVERYTHING unused (including volumes and unreferenced images)
docker system prune -a --volumes -f

# List all Docker volumes
docker volume ls

# Delete unused Docker volumes
docker volume prune -f

# List all Docker virtual networks
docker network ls
```

---

## Part 4: Interview Questions & Answers (Docker & Microservices)

### Q1: "Why do you use Multi-Stage Docker Builds for your `inference-service`?"
**A:** "We use a multi-stage build to separate C++ build tools from our final production runtime image. In Stage 1 (`AS llama-builder`), we install `cmake`, `ninja-build`, and `gcc` to clone and compile the native `llama-server` binary. In Stage 2, we copy **only** the compiled executable and shared `.so` libraries into a clean `python:3.11-slim` base image. This shrinks our production image size from over 1.5GB down to ~300MB and eliminates compiler attack vectors."

### Q2: "How do microservices communicate with each other inside Docker?"
**A:** "When containers run on the same Docker bridge network, Docker's embedded DNS server automatically resolves container service names to their internal IP addresses. For example, the `gateway` container connects to `http://pack-service:8030` or `http://qdrant:6333` using service names directly without hardcoding IP addresses."

### Q3: "What environment variables do you set in Python Dockerfiles, and why?"
**A:** "We set `PYTHONUNBUFFERED=1` so Python flushes `stdout` and `stderr` immediately, ensuring real-time `docker logs` output without log buffering. We also set `PYTHONDONTWRITEBYTECODE=1` to stop Python from generating `.pyc` files, reducing container disk I/O, and `PIP_NO_CACHE_DIR=1` to keep image layers lightweight."
