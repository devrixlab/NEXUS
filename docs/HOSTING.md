# Hosting NEXUS

This guide explains how to deploy and run NEXUS using Docker on a VPS or dedicated server.

## Requirements

- Linux server
- Docker Engine
- Docker Compose plugin
- Git

## 1. Clone the repository

```bash
git clone https://github.com/devrixlab/NEXUS.git
cd NEXUS
```

## 2. Configure environment variables

Create your `.env` file:

```bash
cp .env.example .env
```

Edit `.env` and provide your Telegram API credentials and other required configuration values.

**Never share your `.env` file or commit it to the repository.**

## 3. Build and start NEXUS

Build the Docker image and start the container:

```bash
docker compose up -d --build
```

## 4. Check container status

```bash
docker compose ps
```

## 5. View logs

Display recent logs:

```bash
docker compose logs --tail=100
```

Follow logs in real time:

```bash
docker compose logs -f
```

## 6. Stop NEXUS

```bash
docker compose down
```

## 7. Update NEXUS

Pull the latest changes and rebuild the container:

```bash
git pull
docker compose up -d --build
```

## 8. Restart NEXUS

```bash
docker compose restart
```

## Data persistence

The Docker Compose configuration mounts the project directory:

```yaml
volumes:
  - .:/app
```

This allows files created or modified by NEXUS inside `/app` to persist on the host.

Keep your `.env`, Telegram session files, configuration files and backups secure.

## Troubleshooting

### Container is not starting

Check the logs:

```bash
docker compose logs --tail=200
```

### Rebuild the image

```bash
docker compose down
docker compose build --no-cache
docker compose up -d
```

### Check container status

```bash
docker compose ps -a
```

For additional help, open an issue in the [NEXUS GitHub repository](https://github.com/devrixlab/NEXUS/issues).