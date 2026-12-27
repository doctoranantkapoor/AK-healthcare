#!/bin/bash
# start the harness with the new-feature data (EXTRA=1 NEWF=1) and a throwaway VAPID public key
cd "$(dirname "$0")"
pkill -f "^python3 harness.py"; sleep 0.5
K=$(python3 -c "
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
import base64
k=ec.generate_private_key(ec.SECP256R1())
pub=k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
print(base64.urlsafe_b64encode(pub).decode().rstrip('='))")
(env EXTRA=1 NEWF=${NEWF:-} MEMB=${MEMB:-} CLOSED=${CLOSED:-} VAPID_PUBLIC_KEY=$K nohup python3 harness.py > srv_more.log 2>&1 &)
for i in $(seq 1 40); do curl -s -o /dev/null http://localhost:5056/login && exit 0; sleep 0.5; done
tail -20 srv_more.log; exit 1
