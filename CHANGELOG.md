# Changelog

All notable changes to NEXUS are documented in this file.

## [Unreleased] — Second Global Release

### Added
- CFG 2.0 — universal module configuration interface.
- ConfigManager for handling module configurations.
- GitHub DLM for downloading and managing modules.
- Inline Engine and Inline Manager.
- Automated tests for configuration management and GitHub DLM.
- Separate module categories: System and Downloaded.

### Changed
- Reworked module directory structure.
- Improved module loading and unloading.
- Improved Hikka compatibility.
- Updated module management architecture.
- Reworked CFG to use module-defined configuration schemas.

### Removed
- Legacy CFG settings for prefix, triggers and QR configuration.
- Obsolete currency module.

### Testing
- Added automated tests for core functionality.
- CI workflow configured for multiple Python versions.
- Full test suite successfully passed.

