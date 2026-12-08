"""Structural checks only; scientific truth and owner release approval are separate."""
import argparse
import json
import math
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / 'schema/resource.schema.json').read_text())
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
MOBILE_V1_TEXT = Draft202012Validator({
    '$defs': SCHEMA['$defs'],
    '$ref': '#/$defs/mobileV1LocalizedText',
})


def validate_resource(data):
    errors = [f"{'.'.join(map(str, e.absolute_path))}: {e.message}" for e in VALIDATOR.iter_errors(data)]
    if errors:
        return errors
    sources = {s['id'] for s in data['sources']}
    if len(sources) != len(data['sources']):
        errors.append('Duplicate source ID')

    def walk(value):
        if isinstance(value, float) and not math.isfinite(value):
            errors.append('Non-finite numeric value')
        elif isinstance(value, dict):
            for ref in value.get('source_ids', []):
                if ref not in sources:
                    errors.append(f'Unknown evidence reference: {ref}')
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
    walk(data)
    components = data.get('composition', {}).get('components', [])
    if any(c['fraction_min'] > c['fraction_max'] for c in components):
        errors.append('Inverted composition interval')
    if sum(c['fraction_min'] for c in components) > 1.00000001:
        errors.append('Minimum fractions exceed one')
    expected_units = {'density': 'kg/m3', 'melting_point': 'degC', 'boiling_point': 'degC', 'hardness': 'Mohs'}
    for claim in data['properties']:
        if claim['unit'] != expected_units[claim['name']]:
            errors.append('Property unit mismatch')
    for acquisition in data['acquisition']:
        if acquisition['operation'] in {'distill', 'refine', 'filter', 'extract'} and acquisition['kind'] != 'processing':
            errors.append('Processing operation must declare processing acquisition')
    errors.extend(validate_catalog_review(data, sources))
    return errors


def validate_catalog_review(data, sources):
    """Catalog tier: identity traceable to a listed source and every display name accounted for."""
    catalog = data['review'].get('catalog')
    if not catalog:
        return []
    errors = []
    biological = data['category'] == 'biological'
    identity = catalog['identity']
    if any(ref not in sources for ref in identity['source_ids']):
        errors.append('Unknown catalog identity source')
    accepted = identity.get('accepted_name')
    if biological and not accepted:
        errors.append('Biological catalog check needs the accepted scientific name')
    for lang, check in catalog['names'].items():
        name = data['name'].get(lang)
        if name is None:
            errors.append(f'Catalog name check for missing name.{lang}')
            continue
        if check['basis'] == 'scientific_name':
            if not biological or check['source_ids'] or name != accepted:
                errors.append(f'name.{lang} marked as scientific name must equal the accepted name')
        elif not check['source_ids'] or any(ref not in sources for ref in check['source_ids']):
            errors.append(f'name.{lang} needs a listed name source')
        elif check['basis'] == 'descriptive_term' and biological:
            errors.append(f'name.{lang}: organisms need a sourced common name or the scientific name')
        elif biological and accepted not in name:
            errors.append(f'name.{lang} must keep the accepted scientific name')
    return errors


REVIEWED_STATUSES = {'catalog_checked', 'evidence_checked'}


def validate_directory(path, *, mobile_v1=False, catalog_tier=False):
    errors, seen = [], set()
    paths = sorted(Path(path).rglob('*.json'))
    if not paths:
        return ['No resource files found']
    for file in paths:
        try:
            data = json.loads(file.read_text())
            resource_errors = validate_resource(data)
            errors.extend(f'{file.name}: {e}' for e in resource_errors)
            if mobile_v1 and not resource_errors:
                errors.extend(f"{file.name}: {'.'.join(map(str, e.absolute_path))}: {e.message}"
                              for e in MOBILE_V1_TEXT.iter_errors(data))
            if catalog_tier and not resource_errors and data['review']['status'] not in REVIEWED_STATUSES:
                errors.append(f'{file.name}: catalog tier needs catalog_checked or evidence_checked')
            identifier = data.get('id')
            if identifier in seen:
                errors.append(f'{file.name}: duplicate resource ID {identifier}')
            seen.add(identifier)
        except (ValueError, TypeError, OSError) as error:
            errors.append(f'{file.name}: {error}')
    return errors


def validate_catalog(root=ROOT):
    """Check browse taxonomy and require exactly one index entry per resource."""
    root = Path(root).resolve()
    try:
        ecosystems = json.loads((root / 'catalog/ecosystems.json').read_text())
        index = json.loads((root / 'catalog/resource-index.json').read_text())
    except (OSError, ValueError) as error:
        return [f'Catalog could not be read: {error}']

    errors = []
    if ecosystems.get('schema_version') != 1 or index.get('schema_version') != 1:
        errors.append('Unsupported catalog schema version')
    sources = {source.get('id') for source in ecosystems.get('sources', [])}
    ecosystem_ids = set()
    for item in ecosystems.get('ecosystems', []):
        identifier = item.get('id')
        if identifier in ecosystem_ids:
            errors.append(f'Duplicate ecosystem ID: {identifier}')
        ecosystem_ids.add(identifier)
        if item.get('realm') not in {'terrestrial', 'freshwater', 'marine'}:
            errors.append(f'Unknown ecosystem realm: {identifier}')
        if not item.get('name', {}).get('en') or not item.get('name', {}).get('zh'):
            errors.append(f'Missing ecosystem name: {identifier}')
        if not item.get('source_ids') or any(source not in sources for source in item['source_ids']):
            errors.append(f'Missing ecosystem evidence: {identifier}')

    domain_ids = set()
    for item in index.get('domains', []):
        identifier = item.get('id')
        if identifier in domain_ids:
            errors.append(f'Duplicate domain ID: {identifier}')
        domain_ids.add(identifier)
        if not item.get('name', {}).get('en') or not item.get('name', {}).get('zh'):
            errors.append(f'Missing domain name: {identifier}')

    ids, paths = set(), set()
    resources_root = (root / 'resources').resolve()
    for item in index.get('resources', []):
        identifier, relative = item.get('id'), item.get('path')
        if identifier in ids:
            errors.append(f'Duplicate indexed resource ID: {identifier}')
        ids.add(identifier)
        if relative in paths:
            errors.append(f'Duplicate indexed resource path: {relative}')
        paths.add(relative)
        if not isinstance(relative, str):
            errors.append(f'Invalid resource path: {relative}')
            continue
        path = (root / relative).resolve()
        if not path.is_relative_to(resources_root) or path.suffix != '.json' or not path.is_file():
            errors.append(f'Invalid or missing indexed resource path: {relative}')
            continue
        try:
            resource = json.loads(path.read_text())
            actual_id = resource.get('id')
        except (OSError, ValueError) as error:
            errors.append(f'Indexed resource cannot be read: {relative}: {error}')
            continue
        if actual_id != identifier:
            errors.append(f'Indexed resource ID mismatch: {relative}')
        domains, habitats = item.get('domains'), item.get('ecosystems')
        valid_domains = isinstance(domains, list) and domains and all(
            isinstance(domain, str) and domain in domain_ids for domain in domains)
        valid_habitats = isinstance(habitats, list) and all(
            isinstance(tag, str) and tag in ecosystem_ids for tag in habitats)
        if not valid_domains:
            errors.append(f'Unknown or missing domain for: {identifier}')
        if not valid_habitats:
            errors.append(f'Unknown or missing ecosystem list for: {identifier}')
        if 'ecological_roles' in item:
            roles = item['ecological_roles']
            allowed = {'producer', 'consumer', 'detritivore', 'decomposer'}
            if (resource.get('category') != 'biological'
                    or not valid_domains or 'biosphere' not in domains or not valid_habitats or not habitats
                    or not isinstance(roles, list) or not roles
                    or any(not isinstance(role, str) or role not in allowed for role in roles)
                    or len(set(roles)) != len(roles)):
                errors.append(f'Invalid ecological roles for: {identifier}')

    actual_paths = {path.relative_to(root).as_posix() for path in resources_root.rglob('*.json')}
    for path in sorted(actual_paths - paths):
        errors.append(f'Unindexed resource: {path}')
    for path in sorted(paths - actual_paths):
        errors.append(f'Index points to absent resource: {path}')
    return errors


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', nargs='?', type=Path, default=ROOT / 'resources')
    parser.add_argument('--mobile-v1', action='store_true', help='check all six names and descriptions')
    parser.add_argument('--catalog-tier', action='store_true',
                        help='require every resource to have passed at least the catalog review')
    args = parser.parse_args()
    errors = validate_directory(args.directory, mobile_v1=args.mobile_v1, catalog_tier=args.catalog_tier) + validate_catalog()
    for error in errors:
        print(error)
    print(f'{len(errors)} validation errors; scientific review remains separate')
    raise SystemExit(bool(errors))
