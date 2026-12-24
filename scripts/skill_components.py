"""Shared scope and rights invariants for AEC skill components."""

from pathlib import Path

VALID_RIGHTS_SCOPES = {"aec_authored", "user_authored", "generated_output", "third_party", "unresolved"}
VERIFIED_BUNDLE_RIGHTS_STATUSES = {
    "aec_authored": "aec_authored_license_verified",
    "user_authored": "user_authored_license_verified",
    "generated_output": "generated_output_license_verified",
}


def validate_skill_distribution_rights(name, distribution_scope, rights_scope, creation_origin=None):
    """Reject manifest metadata that could reclassify third-party content as AEC."""
    valid_distribution_scopes = {"aec_bundle", "aec_local_only", "local_external"}
    if distribution_scope not in valid_distribution_scopes:
        raise ValueError(f"skill {name} must declare a recognized distribution_scope")
    if rights_scope not in VALID_RIGHTS_SCOPES:
        raise ValueError(f"skill {name} must declare a recognized rights_scope")
    if rights_scope == "third_party" and distribution_scope != "local_external":
        raise ValueError(f"third-party skill {name} must use local_external distribution_scope")
    if distribution_scope == "local_external" and rights_scope != "third_party":
        raise ValueError(f"local_external skill {name} must declare third_party rights_scope")
    if rights_scope == "generated_output" and (
            distribution_scope not in {"aec_bundle", "aec_local_only"}
            or creation_origin != "assistant_generated"):
        raise ValueError(
            f"skill {name} with generated_output rights must be an assistant-generated AEC component"
        )
    if creation_origin == "assistant_generated" and rights_scope != "generated_output":
        raise ValueError(f"assistant-generated skill {name} must declare generated_output rights_scope")
    if creation_origin == "project_created_for_aec" and (
            distribution_scope not in {"aec_bundle", "aec_local_only"} or rights_scope != "unresolved"):
        raise ValueError(
            f"project-created skill {name} must remain AEC-local with unresolved rights until reviewed"
        )
    return distribution_scope


def validate_skill_release_rights(component, root):
    """Require explicit per-skill rights and license evidence before update distribution."""
    if not isinstance(component, dict) or component.get("type") != "skill":
        return
    if component.get("distribution_scope") != "aec_bundle":
        return

    name = component.get("name")
    rights_scope = component.get("rights_scope")
    validate_skill_distribution_rights(name, "aec_bundle", rights_scope,
                                       component.get("creation_origin"))
    if rights_scope == "unresolved":
        raise ValueError(f"AEC bundle skill {name} has unresolved rights; refusing to distribute it")

    expected_status = VERIFIED_BUNDLE_RIGHTS_STATUSES.get(rights_scope)
    if component.get("rights_review_status") != expected_status:
        raise ValueError(
            f"AEC bundle skill {name} is not explicitly verified for distribution; "
            f"expected rights_review_status {expected_status}"
        )

    holder = component.get("rights_holder")
    license_name = component.get("license")
    license_file = component.get("license_file")
    files = component.get("files")
    skill_root = f"skills/{name}/"
    if not isinstance(holder, str) or not holder.strip():
        raise ValueError(f"AEC bundle skill {name} is missing a rights_holder")
    if not isinstance(license_name, str) or not license_name.strip():
        raise ValueError(f"AEC bundle skill {name} is missing its license identifier")
    if (not isinstance(files, list) or not isinstance(license_file, str) or "\\" in license_file
            or not license_file.startswith(skill_root) or license_file not in files
            or any(part in {"", ".", ".."} for part in license_file.split("/"))):
        raise ValueError(f"AEC bundle skill {name} must list its own license_file in its files inventory")

    license_path = Path(root).joinpath(*license_file.split("/"))
    if license_path.is_symlink() or not license_path.is_file():
        raise ValueError(f"AEC bundle skill {name} license_file is missing or unsafe")
