"""Mirai-Bastel V1 Core.

Minimaler Architektur-Validierungs-Core gemäß V1_SPEC.md und den
archivierten Architecture Decisions (AD-001 Stable IDs, AD-002 Topology,
AD-003 Interactive Operation Lifecycle).

Dieses Paket ist bewusst klein. Ziel ist der Nachweis, dass die im Draft
festgelegten Architekturgrenzen tatsächlich haltbar sind - nicht eine
vollständige Modeling-Feature-Menge.
"""

from .ids import VertexId, EdgeId, FaceId, LayerId, ObjectId, BoneId
from .mesh import (
    DRIVER_COMBINE_RULES, DRIVER_KINDS, GAZE_DRIVER_KINDS, MORPH_DRIVER_KIND, DriverSource, FaceRegion, FaceRegions, LayerKind, Mesh,
    MorphDriver, PointLayerInfo, SymmetryDefinition, combine_values,
)
from .animation import Animation, AnimationLayer, Channel, Key, SampledTrack, Track
from .rig import Bone, JawControl, LidControl, Rig, rest_frame
from .selection import Selection, SelectionMode
from .history import HistoryStack, Command
from .operation import Operation, OperationContext
from .scene import (EyeIris, EyeLook, EyeSpec, LookMaps, LookMaterial, MirrorPair, ObjectMaterial, PaintLayer, RegionLook,
                    PaintStack, Scene, SceneObject, ObjectState, ObjectTransform)
from .serialization import scene_to_dict, scene_from_dict, scene_to_json, scene_from_json
from .operations.move import MoveOperation
from .operations.transform import RotateOperation, ScaleOperation, VertexTransformCommand

__all__ = [
    "VertexId",
    "EdgeId",
    "FaceId",
    "ObjectId",
    "LayerId",
    "BoneId",
    "Mesh",
    "LayerKind",
    "PointLayerInfo",
    "MorphDriver",
    "DRIVER_KINDS",
    "GAZE_DRIVER_KINDS",
    "MORPH_DRIVER_KIND",
    "DRIVER_COMBINE_RULES",
    "DriverSource",
    "SymmetryDefinition",
    "combine_values",
    "Animation",
    "AnimationLayer",
    "Channel",
    "Key",
    "SampledTrack",
    "Track",
    "Bone",
    "LidControl",
    "JawControl",
    "Rig",
    "rest_frame",
    "FaceRegion",
    "FaceRegions",
    "Selection",
    "SelectionMode",
    "HistoryStack",
    "Command",
    "Operation",
    "OperationContext",
    "Scene",
    "SceneObject",
    "ObjectState",
    "ObjectTransform",
    "MirrorPair",
    "ObjectMaterial",
    "EyeSpec",
    "EyeIris",
    "EyeLook",
    "PaintLayer",
    "PaintStack",
    "LookMaterial",
    "LookMaps",
    "RegionLook",
    "scene_to_dict",
    "scene_from_dict",
    "scene_to_json",
    "scene_from_json",
    "MoveOperation",
    "VertexTransformCommand",
    "RotateOperation",
    "ScaleOperation",
]
