"""Resolve patch checkboxes to complete, hash-pinned firmware recipes.

Dependencies are included before a firmware source is downloaded or decoded.
Components from different recipes are never stacked or mixed.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Selection:
    choice: str
    requested: tuple[str, ...]
    included: tuple[str, ...]

    def report(self):
        return dict(requested_features=list(self.requested),included_features=list(self.included),
            dependencies_added=[key for key in self.included if key not in self.requested],
            complete_recipe=self.choice,independent_deltas_combined=False)


def feature_definitions(manifest):
    value=manifest.get('patch_selection')
    if not isinstance(value,dict) or value.get('schema')!=1:
        raise ValueError('The patch catalog has no reviewed checkbox dependencies')
    features=value.get('features');recipes=value.get('recipes')
    if (not isinstance(features,dict) or not features or not isinstance(recipes,dict)
            or set(recipes)!=set(manifest['choices']) or recipes.get('restore')!=[]):
        raise ValueError('Patch recipes and checkbox choices disagree')
    if not set(features)<=(set(manifest['choices'])-{'restore'}):
        raise ValueError('Unreviewed patch feature in the catalog')
    for key,item in features.items():
        if (not isinstance(item,dict) or not isinstance(item.get('label'),str)
                or not isinstance(item.get('description'),str)
                or not isinstance(item.get('requires'),list)
                or len(item['requires'])!=len(set(item['requires']))
                or any(dep not in features or dep==key for dep in item['requires'])):
            raise ValueError('Invalid patch dependency: '+key)
    def closure(keys,visiting=None):
        visiting=set() if visiting is None else visiting
        result=set()
        for key in keys:
            if key in visiting:raise ValueError('Cyclic patch dependencies')
            result.add(key)
            result.update(closure(features[key]['requires'],visiting|{key}))
        return result
    seen=set()
    for choice,keys in recipes.items():
        if (not isinstance(keys,list) or len(keys)!=len(set(keys))
                or any(key not in features for key in keys)
                or set(keys)!=closure(keys) or frozenset(keys) in seen):
            raise ValueError('A firmware recipe has missing or ambiguous dependencies')
        seen.add(frozenset(keys))
    for key in features:
        if frozenset(closure([key])) not in seen:
            raise ValueError('No complete firmware recipe for '+key)
    return features


def resolve_selection(requested,manifest):
    features=feature_definitions(manifest);recipes=manifest['patch_selection']['recipes']
    if isinstance(requested,str):
        if requested not in recipes:raise ValueError('Choose supported patches or stock restore')
        wanted=set(recipes[requested])
    else:
        if not isinstance(requested,(tuple,list,set,frozenset)) or any(not isinstance(x,str) for x in requested):
            raise ValueError('Patch selection must contain feature identifiers')
        wanted=set(requested)
    if not wanted<=set(features):raise ValueError('A selected patch is unavailable for this camera')
    included=set(wanted);pending=list(wanted)
    while pending:
        for dep in features[pending.pop()]['requires']:
            if dep not in included:included.add(dep);pending.append(dep)
    matches=[choice for choice,keys in recipes.items() if set(keys)==included]
    if len(matches)!=1:raise ValueError('This patch combination has no reviewed complete firmware recipe')
    return Selection(matches[0],tuple(key for key in features if key in wanted),
                     tuple(key for key in features if key in included))


def toggle_feature(requested,key,enabled,manifest):
    """Removing a dependency also removes the features that require it."""
    features=feature_definitions(manifest)
    if key not in features:raise ValueError('Patch is unavailable for this camera')
    wanted=set(requested)
    if enabled:wanted.add(key)
    else:
        wanted={item for item in wanted if key not in resolve_selection([item],manifest).included}
    return resolve_selection(wanted,manifest)
