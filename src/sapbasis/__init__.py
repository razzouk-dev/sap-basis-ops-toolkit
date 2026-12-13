"""sap-basis-ops-toolkit: operations tooling for SAP NetWeaver / ABAP Platform."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("sap-basis-ops-toolkit")
except PackageNotFoundError:  # running from a source checkout without installation
    __version__ = "0.0.0+local"

__all__ = ["__version__"]
