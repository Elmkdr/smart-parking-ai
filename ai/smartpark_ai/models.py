"""Patch classifiers: free (0) vs occupied (1).

* mAlexNet — the "mini AlexNet" of Amato et al., "Deep learning for decentralized
  parking lot occupancy detection", Expert Systems with Applications 72 (2017),
  the reference CNN of CNRPark+EXT: 3 conv layers (16, 20, 30 filters) and
  2 fully connected layers (48, 2). Trained from scratch.
* MobileNetV3-Small — torchvision implementation (Howard et al., 2019),
  ImageNet-pretrained, last layer replaced by a 2-class layer (fine-tuned).
"""
from __future__ import annotations

import torch
from torch import nn

MODELS = ("mobilenet_v3_small", "malexnet")


class MAlexNet(nn.Module):
    def __init__(self, num_classes: int = 2, input_size: int = 128):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 16, kernel_size=11, stride=4), nn.ReLU(inplace=True),
            nn.MaxPool2d(3, 2), nn.LocalResponseNorm(5),
            nn.Conv2d(16, 20, kernel_size=5, padding=2), nn.ReLU(inplace=True),
            nn.MaxPool2d(3, 2), nn.LocalResponseNorm(5),
            nn.Conv2d(20, 30, kernel_size=3, padding=1), nn.ReLU(inplace=True),
            nn.MaxPool2d(3, 2),
        )
        with torch.no_grad():
            n = self.features(torch.zeros(1, 3, input_size, input_size)).numel()
        self.classifier = nn.Sequential(nn.Flatten(), nn.Linear(n, 48), nn.ReLU(inplace=True), nn.Linear(48, num_classes))

    def forward(self, x):
        return self.classifier(self.features(x))


def build_model(name: str, input_size: int = 128, pretrained: bool = True) -> nn.Module:
    if name == "malexnet":
        return MAlexNet(2, input_size)
    if name == "mobilenet_v3_small":
        from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

        m = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1 if pretrained else None)
        m.classifier[-1] = nn.Linear(m.classifier[-1].in_features, 2)
        return m
    raise ValueError(f"unknown model {name!r}; choose from {MODELS}")


def count_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())
