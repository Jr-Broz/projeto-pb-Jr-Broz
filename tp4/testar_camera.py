#!/usr/bin/env python3
"""Mesma cena, quatro posicoes de camera, para escolher o enquadramento."""
import cv2, numpy as np
from metadrive.envs.metadrive_env import MetaDriveEnv
from metadrive.component.sensors.rgb_camera import RGBCamera
from metadrive.policy.idm_policy import IDMPolicy

POSES = [
    ("atual  (0, 0.8, 1.5)",   (0.0,  0.8, 1.5), (0, 0, 0)),
    ("capo   (0, 2.0, 1.1)",   (0.0,  2.0, 1.1), (0, 0, 0)),
    ("teto   (0, 0.0, 2.2)",   (0.0,  0.0, 2.2), (0, -3, 0)),
    ("tras   (0,-7.0, 3.0)",   (0.0, -7.0, 3.0), (0, -8, 0)),
]

env = MetaDriveEnv(dict(
    use_render=False, image_observation=True, norm_pixel=False,
    sensors={"rgb_camera": (RGBCamera, 480, 320)},
    vehicle_config=dict(image_source="rgb_camera"),
    stack_size=1, agent_policy=IDMPolicy,
    traffic_density=0.15, num_scenarios=2, start_seed=3, accident_prob=0.8))

obs, _ = env.reset()
for _ in range(90):
    obs, *_ = env.step([0.0, 0.6])

agente = getattr(env, "agent", None) or env.vehicle
cam = env.engine.get_sensor("rgb_camera")
tiras = []
for nome, pos, hpr in POSES:
    img = np.asarray(cam.perceive(to_float=False, new_parent_node=agente.origin,
                                  position=pos, hpr=hpr)).copy()
    cv2.rectangle(img, (0, 0), (img.shape[1], 22), (0, 0, 0), -1)
    cv2.putText(img, nome, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    tiras.append(img)
    print(f"  {nome}  shape={img.shape}  brilho={np.mean(img):.1f}")

cima = np.hstack(tiras[:2]); baixo = np.hstack(tiras[2:])
cv2.imwrite("/home/joao/projeto-pb/tp4/saidas/camera_opcoes.png", np.vstack([cima, baixo]))
print("\ngravado: ~/projeto-pb/tp4/saidas/camera_opcoes.png")
env.close()
