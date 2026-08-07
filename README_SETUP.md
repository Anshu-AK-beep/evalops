cp .env.example .env
docker compose up -d
docker compose ps          # both should show "healthy" within ~10s
docker exec -it evalops-postgres psql -U evalops -d evalops -c '\dx'   # confirm vector extension listed
