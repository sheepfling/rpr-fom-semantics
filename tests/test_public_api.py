"""Check the supported Python namespace, including generated modules."""

import ast
import tomllib
from collections.abc import Callable, Iterator
from ctypes import Structure
from importlib import import_module
from inspect import get_annotations, getsource, isfunction, ismethod, unwrap
from pathlib import Path
from pkgutil import walk_packages
from types import MappingProxyType
from typing import Final, TypeAliasType, get_args, get_origin, get_type_hints
from unittest import TestCase

from rpr_fom import rpr3
from rpr_fom.rpr3 import enums, records, registry, static_record_arrays
from rpr_fom.rpr3.dynamic import Profile
from rpr_fom.rpr3.registry import Datatype

_MODULES: Final = (
    rpr3,
    *(
        import_module(info.name)
        for info in walk_packages(rpr3.__path__, f"{rpr3.__name__}.")
        if "._" not in info.name
    ),
)
_EXPORTS: Final = MappingProxyType(
    {
        f"{module.__name__}.{name}": getattr(module, name)
        for module in _MODULES
        for name in module.__all__
    }
)
_PUBLIC_IDS: Final = frozenset(id(value) for value in _EXPORTS.values())


def _public_hints(cls: type) -> Iterator[tuple[str, object]]:
    for name, hint in get_type_hints(cls).items():
        if not name.startswith("_"):
            yield name, hint
    if issubclass(cls, Structure):
        for name, field_type, *_ in cls._fields_:
            if not name.startswith("_"):
                yield name, field_type
    for base in cls.__mro__:
        if base.__module__.split(".")[0] != "rpr_fom":
            continue
        for name, method in vars(base).items():
            if name.startswith("_") and name not in ("__init__", "__new__"):
                continue
            if isinstance(method, (staticmethod, classmethod)):
                method = getattr(base, name)
            if isinstance(method, property):
                method = method.fget
            if not callable(method):
                continue
            method = unwrap(method)
            if isfunction(method) or ismethod(method):
                for param, hint in get_type_hints(method).items():
                    yield f"{name}.{param}", hint


class PublicApiTests(TestCase):
    def test_tooling_targets_declared_python_floor(self) -> None:
        project = Path(__file__).resolve().parents[1] / "pyproject.toml"
        with project.open("rb") as stream:
            config = tomllib.load(stream)
        minimum = config["project"]["requires-python"].removeprefix(">=")
        tools = config["tool"]
        self.assertEqual(tools["pyright"]["pythonVersion"], minimum)
        self.assertEqual(
            tools["ruff"]["target-version"], "py" + minimum.replace(".", "")
        )

    def test_package_exports(self) -> None:
        self.assertCountEqual(
            rpr3.__all__,
            [
                "DecodeError",
                "EncodeBuffer",
                "EntityIdentifier",
                "EntityType",
                "FederateIdentifier",
                "FixedRecord",
                "Location",
                "Orientation",
            ],
        )

    def test_static_exports_follow_imports(self) -> None:
        for module in _MODULES:
            with self.subTest(module=module.__name__):
                tree = ast.parse(getsource(module))
                self.assertIsNotNone(ast.get_docstring(tree))
                declaration = next(
                    node
                    for node in tree.body[1:]
                    if not isinstance(node, (ast.Import, ast.ImportFrom))
                )
                match declaration:
                    case (
                        ast.Assign(targets=[ast.Name(id="__all__")], value=value)
                        | ast.AnnAssign(target=ast.Name(id="__all__"), value=value)
                    ):
                        assert isinstance(value, (ast.Tuple, ast.List))
                        self.assertEqual(ast.literal_eval(value), module.__all__)
                    case _:
                        self.fail("Expected a static __all__ immediately after imports")

    def test_module_constants_are_final_and_immutable(self) -> None:
        for module in _MODULES:
            hints = get_annotations(module, eval_str=True)
            for node in ast.parse(getsource(module)).body:
                if isinstance(node, ast.Assign):
                    targets = node.targets
                elif isinstance(node, ast.AnnAssign):
                    targets = [node.target]
                else:
                    continue
                for target in targets:
                    if not isinstance(target, ast.Name) or target.id == "__all__":
                        continue
                    name = target.id
                    with self.subTest(module=module.__name__, name=name):
                        self.assertTrue(name.isupper())
                        self.assertEqual(
                            name.startswith("_"), name not in module.__all__
                        )
                        hint = hints.get(name)
                        self.assertTrue(hint is Final or get_origin(hint) is Final)
                        self.assertNotIsInstance(
                            getattr(module, name), (dict, list, set)
                        )

    def test_declared_exports_are_unique_and_available(self) -> None:
        for module in _MODULES:
            with self.subTest(module=module.__name__):
                self.assertTrue(module.__all__)
                self.assertEqual(len(module.__all__), len(set(module.__all__)))
                for export in module.__all__:
                    self.assertFalse(export.startswith("_"), export)
                    self.assertTrue(hasattr(module, export), export)

    def test_public_types_have_supported_imports(self) -> None:
        # Value and NamedValue are recursive aliases.
        seen: set[TypeAliasType] = set()

        def check(path: str, hint: object) -> None:
            if isinstance(hint, (type, TypeAliasType)):
                if (hint.__module__ or "").split(".")[0] == "rpr_fom":
                    self.assertTrue(id(hint) in _PUBLIC_IDS, f"{path} requires {hint}")
                if isinstance(hint, TypeAliasType) and hint not in seen:
                    seen.add(hint)
                    check(path, hint.__value__)
            origin = get_origin(hint)
            if origin is not None:
                check(path, origin)
            args = get_args(hint)
            if origin is tuple and args and args[-1] is not Ellipsis:
                self.fail(
                    f"{path} exposes a positional record. Use named fields or document a protocol exception."
                )
            # Callable[[A, B], C] groups its parameter annotations in a list.
            if origin is Callable and args and args[0].__class__ is list:
                args = (*args[0], *args[1:])
            for arg in args:
                check(path, arg)

        for module in _MODULES:
            for name, hint in get_annotations(module, eval_str=True).items():
                if name in module.__all__:
                    check(f"{module.__name__}.{name}", hint)
        for path, value in _EXPORTS.items():
            if callable(value):
                value = unwrap(value)
            if isinstance(value, type):
                for member, hint in _public_hints(value):
                    check(f"{path}.{member}", hint)
            elif isfunction(value):
                for param, hint in get_type_hints(value).items():
                    check(f"{path}.{param}", hint)
            else:
                check(path, value)
                check(path, value.__class__)

    def test_discovered_types_are_the_exported_classes(self) -> None:
        for entry in registry.search(""):
            with self.subTest(key=entry.key):
                datatype = registry.datatype(entry.key)
                self.assertIs(datatype.entry, entry)
                if entry.kind == "enum" or entry.codec in {
                    "standalone",
                    "static_record",
                }:
                    cls = datatype.python_type
                    self.assertIsNotNone(cls)
                    self.assertIn(id(cls), _PUBLIC_IDS, f"{cls} has no public import")

        for key, codec in static_record_arrays.codecs().items():
            with self.subTest(key=key):
                array = registry.datatype(key)
                self.assertIs(array.named_codec, codec)
                element = array.element
                assert element is not None
                self.assertIs(codec.element, registry.datatype(element.key).python_type)

    def test_dependencies_are_not_reexported(self) -> None:
        self.assertIs(get_type_hints(Datatype.decode)["profile"], Profile)
        self.assertNotIn("Profile", registry.__all__)
        self.assertNotIn("IntEnum", enums.__all__)
        self.assertNotIn("dataclass", records.__all__)
        self.assertNotIn("Buffer", records.__all__)
        self.assertNotIn("CAbi", records.__all__)
