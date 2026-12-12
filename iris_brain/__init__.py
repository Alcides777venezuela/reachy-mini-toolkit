"""Iris como cerebro, Reachy Mini como cuerpo (Fase 1)."""

from .bridge import IrisClient, IrisReachyBridge, IrisReply, MockReachy, SdkReachy
from .emotions import Keyframe, Pose, build_timeline, estimate_speech_seconds

__all__ = [
    "IrisClient", "IrisReachyBridge", "IrisReply", "MockReachy", "SdkReachy",
    "Keyframe", "Pose", "build_timeline", "estimate_speech_seconds",
]
