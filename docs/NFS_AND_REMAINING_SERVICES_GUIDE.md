# Remaining Microservices & NFS Technical Guide — PIHUB Architecture

This document provides a technical guide covering the **remaining microservices** in the PIHUB repository (`voice-service`, `curriculum-builder`, `certification/quality-services`) and an in-depth breakdown of **NFS (Network File System)** architecture, configuration, flags, and CLI commands.

---

## Part 1: The Remaining Microservices

```mermaid
flowchart TD
    subgraph "Main Server Compute Cluster"
        VS[Voice Service :8025<br/>• Text-to-Speech gTTS / PyDub<br/>• Real-Time Audio Chunk Streaming]
        CB[Curriculum Builder<br/>• Curriculum Graph Serialization<br/>• Subject/Topic Normalization]
        CQ[Certification & Content Quality<br/>• Quality Gates & Benchmark Audits]
    end

    subgraph "NFS Shared File System"
        NFSStorage[/shared/generated_pack & /shared/work]
    end

    VS --> NFSStorage
    CB --> NFSStorage
    CQ --> NFSStorage
```

### 1. `voice-service` (Audio & Text-to-Speech Engine)
* **Location**: `backend/voice-service/`
* **Role**: Converts generated AI tutor text into streamable audio bytes and handles speech processing.
* **Key Components**:
  * **TTS Providers (`gTTS`, `pydub`, `svara_local_provider.py`)**: Synthesizes regional language text (Kannada, Hindi, English) into MP3/WAV audio streams.
  * **WebSocket Integration**: Connects with `gateway` (`/api/v1/voice/stream`) to stream binary audio frames in real time with zero buffering (`proxy_buffering off` in Nginx).

### 2. `curriculum-builder` (Curriculum Graph & Knowledge Engine)
* **Location**: `backend/curriculum-builder/`
* **Role**: Constructs the structured relationship graph connecting courses, subjects, chapters, topics, and concepts (`curriculum_graph.json`).
* **Key Components**:
  * **Enrichment Registry (`enrichment_registry.py`)**: Maps textbook chapters to external educational resources (PhET simulations, GeoGebra models, videos).
  * **Topic Normalization (`topic_normalization.py`)**: Standardizes diverse textbook names (e.g. mapping "Photosynthesis in Plants", "Plant Nutrition", and "Light & Food" to a canonical concept ID).

### 3. `certification` & Quality Services (`content_quality`, `content_forensics`)
* **Location**: `backend/certification/`, `backend/content_quality/`, `backend/content_forensics/`
* **Role**: Automated pedagogical quality audit engine.
* **Key Components**:
  * **Quality Gate Benchmarking**: Evaluates generated quizzes, summaries, and flashcards against readability, distractor validity, and factual accuracy.
  * **Audit Reports**: Produces compliance markdown reports (e.g. `GRADE8_FINAL_QUALITY_GATE_REPORT.md`).

---

## Part 2: NFS (Network File System) Deep Dive & Command Masterclass

### What is NFS?
**NFS (Network File System)** is a distributed file system protocol developed by Sun Microsystems. It allows a client machine (Raspberry Pi) to mount a directory located on a remote server (Ubuntu Main Server) over a local network and access files **as if they were stored on its own local disk**.

```mermaid
flowchart LR
    subgraph "Main Server (akash-ubuntu.local)"
        ServerDisk[Disk Storage<br/>/home/akash/Desktop/PIHUB/...]
        NFSServer[nfs-kernel-server<br/>Exports via Port 2049]
        ServerDisk --> NFSServer
    end

    NFSServer -- "Local LAN (NFSv4 Protocol)" --> NFSClient

    subgraph "Raspberry Pi Edge Node (pi.local)"
        NFSClient[Docker Volume Driver / nfs-common]
        PiApp[pack-service / experiment-service]
        NFSClient --> PiApp
    end
```

### Why NFS is Critical for PIHUB
1. **Zero Storage Footprint on Raspberry Pi**: Textbooks, vector indexes, and generated content packs total tens of gigabytes. A Raspberry Pi's 16GB/32GB SD card would quickly run out of space.
2. **Zero Duplicate Storage**: The main server writes generated packs directly to disk, and the Pi reads them instantly over Wi-Fi/Ethernet without transferring files.

---

### Step-by-Step NFS Server Configuration (Main Ubuntu Server)

#### 1. Install NFS Server Package
```bash
sudo apt update
sudo apt install -y nfs-kernel-server
```

#### 2. Configure `/etc/exports` (The NFS Access Rules File)
Open `/etc/exports` in a text editor (`sudo nano /etc/exports`) and add the exported directories:
```text
/home/akash/Desktop/PIHUB/backend/volumes/shared_storage *(rw,sync,no_subtree_check,no_root_squash)
/home/akash/Desktop/PIHUB/generated_pack *(ro,sync,no_subtree_check,no_root_squash)
/home/akash/Desktop/PIHUB/TEXTBOOKS *(ro,sync,no_subtree_check,no_root_squash)
/home/akash/Desktop/PIHUB/phet_downloads *(ro,sync,no_subtree_check,no_root_squash)
```

#### Explanation of NFS Export Flags:
* `*`: Allows any IP address on the local network to mount the export (can be restricted to subnet like `192.168.1.0/24`).
* `rw` / `ro`: **Read-Write** (`rw`) for shared storage; **Read-Only** (`ro`) for static textbooks to prevent accidental deletion by clients.
* `sync`: Forces the server to commit changes to physical disk before responding to the client (guarantees data integrity).
* `no_subtree_check`: Disables subtree checking. Improves performance and stability when subdirectories are renamed.
* `no_root_squash`: Allows `root` users inside Docker containers on the Pi to access files with root permissions.

#### 3. Apply Export Rules & Restart NFS Service
```bash
# Export all directories defined in /etc/exports
sudo exportfs -a

# Restart NFS Kernel Server daemon
sudo systemctl restart nfs-kernel-server

# Verify active NFS exports
sudo exportfs -v
```

---

### Step-by-Step NFS Client Configuration & Docker Integration (Raspberry Pi)

#### 1. Install NFS Client Helper Package
```bash
sudo apt update
sudo apt install -y nfs-common
```

#### 2. Test Mounting Manually (CLI Verification)
```bash
# Check what exports are available on the Ubuntu main server
showmount -e akash-ubuntu.local

# Create local mount directory and test mount
sudo mkdir -p /mnt/shared_test
sudo mount -t nfs -o nfsvers=4 akash-ubuntu.local:/home/akash/Desktop/PIHUB/generated_pack /mnt/shared_test

# Verify mount success
df -h | grep nfs
```

#### 3. Native Docker Compose NFS Integration (`docker-compose.pi.yml`)
Instead of mounting NFS in Linux `/etc/fstab`, PIHUB mounts NFS directories directly inside Docker containers using Docker's `local` volume driver with `type: nfs`:

```yaml
volumes:
  shared_storage:
    driver: local
    driver_opts:
      type: nfs
      o: addr=akash-ubuntu.local,rw,nolock,hard,nointr,nfsvers=4
      device: ":/home/akash/Desktop/PIHUB/backend/volumes/shared_storage"

  nfs_generated_pack:
    driver: local
    driver_opts:
      type: nfs
      o: addr=akash-ubuntu.local,ro,nolock,hard,nointr,nfsvers=4
      device: ":/home/akash/Desktop/PIHUB/generated_pack"
```

#### Explanation of Docker NFS Driver Options (`o:`):
* `addr=akash-ubuntu.local`: Hostname or IP address of the main server export host.
* `nfsvers=4`: Enforces **NFS Version 4** (runs on single TCP port 2049, eliminating legacy portmapper RPC issues).
* `nolock`: Disables file locking (prevents file lock deadlocks over wireless networks).
* `hard`: Configures the client to retry indefinitely if the server goes down, preventing application I/O crash errors.
* `nointr`: Prevents signals from interrupting hard-mounted I/O operations.

---

### NFS Troubleshooting Command Cheat Sheet

| Command | Purpose / Description |
| :--- | :--- |
| `showmount -e <server-ip>` | Lists all directories exported by remote NFS server. |
| `sudo exportfs -a` | Re-exports all directories defined in `/etc/exports`. |
| `sudo exportfs -r` | Re-evaluates `/etc/exports` and synchronizes active list. |
| `sudo exportfs -v` | Displays current active exports with all applied flags (`rw`, `sync`, etc.). |
| `rpcinfo -p <server-ip>` | Checks active RPC services and ports (Port 2049 for NFS, 111 for portmapper). |
| `nfsstat -c` / `nfsstat -s` | Displays NFS client (`-c`) or server (`-s`) statistics and RPC call counts. |
| `mountpoint /path/to/dir` | Checks if a specific local directory is an active mount point. |
| `sudo umount -f -l /path` | Forcefully (`-f`) and lazily (`-l`) unmounts a stuck NFS directory. |

---

## Interview Questions & Answers (NFS & Architecture)

### Q1: "How do you share gigabytes of content between your central server and Raspberry Pi without filling the Pi's storage?"
**A:** "We use **NFS (Network File System v4)**. The main server exports directories like `/generated_pack` and `/TEXTBOOKS` over NFS. On the Raspberry Pi, we configure Docker Compose volume drivers with `type: nfs` pointing to `akash-ubuntu.local`. This allows containers on the Pi to read files directly from the server's disk over local LAN with zero storage overhead on the Pi."

### Q2: "What is the difference between `rw` and `ro` flags in `/etc/exports`?"
**A:** "`rw` stands for Read-Write, allowing client nodes to write or modify files on the server's disk. `ro` stands for Read-Only, which we use for static textbook libraries to ensure clients cannot accidentally delete or corrupt primary curriculum files."

### Q3: "Why specify `nfsvers=4` and `nolock` in Docker NFS volume options?"
**A:** "`nfsvers=4` forces NFS Version 4, which operates cleanly over a single TCP port (2049) and avoids legacy rpcbind/portmapper issues. `nolock` turns off file locking over the network, preventing application deadlocks if the local classroom Wi-Fi experiences brief signal drops."
