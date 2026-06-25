#!/bin/sh
set -eu

IMAGE_NAME="${IMAGE_NAME:-simple-linear-fea-ubuntu-cli}"
OUTPUT_DIR="${1:-results}"
OUTPUT_FILE="cantilever_plate_100_nodes.out.txt"

mkdir -p "$OUTPUT_DIR"

docker build -t "$IMAGE_NAME" .
docker run --rm \
    -v "$(pwd)/$OUTPUT_DIR:/work" \
    "$IMAGE_NAME" \
    /app/examples/cantilever_plate_100_nodes.deck \
    -o "/work/$OUTPUT_FILE"

printf 'Wrote %s/%s\n' "$OUTPUT_DIR" "$OUTPUT_FILE"
