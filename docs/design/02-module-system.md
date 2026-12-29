# 02 - Module system

## Purpose

The module system lets one server install service pages from one or more
server-modules repositories without copying backend code into the server flake.
The canonical engine in `ojuny-server-modules` discovers the repositories,
validates their contracts, resolves duplicate services, produces a manifest
and imports the installed pages.

## Actors

| Actor | Responsibility |
| --- | --- |
| `ojuny-server-modules` | Canonical engine, default registry, `mkRepository`, factories, CLI, templates, manifest generator and author documentation. |
| Additional module repository | Imports `ojuny-server-modules`, exposes `serverModules.repository.<name>` and provides modules and factories. |
| `ojuny-modular-server` | Adds module repositories as flake inputs, imports the engine, carries installed pages and enables the global switch. |
| `server-modules` CLI | Reads the manifest, renders pages, installs, ensures, reinstalls, removes and checks. |
| `server-modules` widget | Configures repositories and calls the CLI from `nix-settings-gui` and `nix-web-gui`. |

## Canonical engine

The canonical engine is imported from the `ojuny-server-modules` input. It
exposes a flake-parts module named `serverModulesEngine`. The module:

- declares `ojuny.servermodules`;
- discovers every input with `serverModules.repository`;
- validates repository and module contracts;
- resolves duplicate service IDs;
- generates `/etc/ojuny/server-modules/inputs.json`;
- imports installed `server-*` page modules and gates the manifest on the
  global switch;
- provides the `server-modules` package and app.

The engine is imported once. Additional module repositories do not carry a
copy of the engine.

## Repository self-registration

A module repository opts in by exposing exactly this output path:

```nix
serverModules.repository.<name> = {
  url = "git+https://example.invalid/acme/server-modules";
  apiVersion = 1;
  baseContractVersion = 1;

  modules = {
    <id> = {
      id = "<id>";
      name = "Display name";
      description = "A description longer than one word.";
      version = 1;
      backendVersion = 1;
      kind = "service";
      factory = "mk<Service>";
      optionPath = "<option_path>";
      page = ./modules/<id>/page.nix;
      dependencies = [ ];
      requiresRepositories = [ ];
      reusable = false;
      defaultInstance = null;
      services = [
        {
          name = "Nextcloud";
          hostName = "cloud";
          protocol = "http";
          port = 8085;
          expose = "proxy";
          authentication = "integrated";
        }
      ];
    };
  };
};
```

A service or reusable module may declare an optional `services` list. Each
entry carries a display `name`, a nullable `hostName` (`{instance}` is replaced
for reusable modules), `protocol` (`http`, `https`, `tcp` or `udp`), `port`,
`expose` (`proxy`, `direct`, `vpn-only` or `local`) and `authentication`
(`separate`, `integrated`, `shared` or `none`; `integrated` means system PAM
or the integrated Nix-backed LDAP directory). A meta entry uses `kind = "meta"` and
`members` instead of `factory`, `page`, `reusable` and `defaultInstance`; it
has no service entries.

The engine checks `serverModules.repository` on every input. An input without
that path is ignored.

### Repository helper

The canonical repository exposes:

```nix
lib.mkRepository = {
  name,
  url,
  apiVersion ? 1,
  baseContractVersion ? 1,
  modules,
}: { /* validated serverModules.repository.<name> */ };
```

`mkRepository` validates:

- the repository name matches `[a-z][a-z0-9_-]*`;
- the URL is non-empty;
- the API version is supported by the engine;
- every module ID matches `[a-z][a-z0-9-]*`;
- every service module has a factory, a page and a valid option path;
- every `services` entry has a non-empty name, an optional string or null
  host name (`{instance}` only for reusable modules), a valid protocol, port,
  expose mode and authentication mode;
- every meta-module has at least one member;
- every dependency, integration and member is a local ID or `<repo>:<id>`, or a non-empty unique `{ anyOf = [ ... ]; }` group;
- every required repository is a valid name;
- no module ID appears twice in one repository.

An additional repository imports `ojuny-server-modules` and calls
`lib.mkRepository`.

## Repository identity

Repositories are keyed by the declared name, not the flake input name. The
declared name is stable when the input alias changes. It must be unique across
all inputs. The engine compares the declared URL with the locked URL from
`flake.lock` and records both. The locked URL is formatted canonically from the
locked node rather than the store path: `github`, `gitlab` and `sourcehut` nodes
render as `<type>:<owner>/<repo>` (with `?host=<host>` when present), a node
with `url` uses that URL, and a path input uses its path. A mismatch is a
warning because aliases and mirrors are legitimate. The locked store path
remains the install source. The flake input name remains the identity used by
the generated page import.

## Configuration

The engine declares `ojuny.servermodules`:

```nix
ojuny.servermodules = {
  enable = false;

  repositories.<name> = {
    enable = false;
    prio = 0;
  };

  duplicatePolicy = "priority";
};
```

`duplicatePolicy` is `"priority"` or `"prefix"`.

The base page on `ojuny-modular-server` sets:

```nix
ojuny.servermodules = {
  enable = true;
  repositories.ojuny-server-modules.enable = true;
};
```

Additional repositories are disabled by default. The widget writes an enable
entry when the user enables a discovered repository. The engine option default
is false so another consumer can opt in without inheriting the server default.

## Discovery

The engine iterates every flake input. It reads `serverModules.repository`
when the input is an attribute set and that path exists. It registers every
repository entry it finds. The canonical repository registers itself through
the same path.

A repository input is added by editing the base `flake.nix` or by using the
GUI Flake Inputs page, then running `nix flake lock` and rebuilding. The
manifest is generated from the locked inputs. No network access is needed to
browse or install after the lock is present.

## Enablement

- Disabled repositories do not participate in catalogue resolution.
- Disabling a repository hides it from the catalogue and blocks new installs
  from the widget.
- Installed pages from a disabled repository continue to evaluate because the
  input is still present.
- `server-modules check` reports installed pages whose source repository is
  disabled.
- Removing the input while pages from it remain installed fails evaluation with
  the orphaned page assertion.

## Duplicate resolution

Service IDs must be unique in the resolved catalogue.

### Priority mode

- The default mode.
- The higher `prio` number wins.
- The default priority is `0`.
- Equal priority on a duplicate is an error naming both repositories.
- Disabled repositories do not participate.
- Only the winning repository exposes the module.

### Prefix mode

- Only colliding IDs are renamed.
- Unique IDs keep their name.
- The prefix is `<repo>_<id>`.
- The option path root is prefixed too, for example `acme_media.movies`, so two
  prefixed duplicates cannot declare the same options.
- The repository name may contain hyphens. The option-path prefix replaces
  hyphens with underscores, so the result is safe in a Nix attribute path.
- The widget shows the resolved service ID, source repository and option path.
- A reusable instance becomes `<repo>_<id>_<instance>`.

A policy change does not rewrite installed pages. Installed pages are
authoritative. `server-modules check` reports a page whose source is no longer
the resolved provider.

## Manifest

`serverModulesEngine` writes `/etc/ojuny/server-modules/inputs.json` at build
time. The shape is:

```json
{
  "schemaVersion": 1,
  "apiVersion": 1,
  "baseContractVersion": 1,
  "duplicatePolicy": "priority",
  "serverHost": "ojuny.lan",
  "repositories": [
    {
      "name": "ojuny-server-modules",
      "input": "ojuny-server-modules",
      "declaredUrl": "github:ojuny-project/ojuny-server-modules",
      "lockedUrl": "github:ojuny-project/ojuny-server-modules",
      "rev": "<locked revision>",
      "path": "/nix/store/<input>",
      "enabled": true,
      "prio": 0
    }
  ],
  "modules": [
    {
      "repo": "ojuny-server-modules",
      "id": "nextcloud",
      "name": "Nextcloud",
      "description": "Cloud storage, calendar and contacts service.",
      "version": 2,
      "backendVersion": 1,
      "kind": "service",
      "factory": "mkNextcloud",
      "optionPath": "nextcloud",
      "page": "/nix/store/<input>/modules/nextcloud/page.nix",
      "dependencies": ["databases"],
      "integration": [],
      "requiresRepositories": ["ojuny-server-modules"],
      "reusable": false,
      "defaultInstance": null,
      "services": [
        {
          "name": "Nextcloud",
          "hostName": "cloud",
          "protocol": "http",
          "port": 8085,
          "expose": "proxy",
          "authentication": "integrated"
        }
      ]
    }
  ]
}
```

`serverHost` is the configured server host name and top-level domain,
`${networking.hostName}.${ojuny.domain}`. Each module record carries its
`services` list from module metadata; a meta-module carries an empty list or
omits it. A reusable module's service `hostName` may contain the `{instance}`
placeholder, which the widget substitutes with the selected instance.

The store paths are embedded with Nix path context so the inputs stay in the
system closure. The manifest is the only catalogue input for the CLI and both
GUIs. It is readable offline. `lockedUrl` is the canonical repository URL
formatted from `flake.lock`; `path` is the locked store path used for page
templates, not the locked URL.

The manifest records the built configuration. The widget overlays the current
`ojuny.servermodules` values when it lists repositories and resolves a module,
then passes the resolved repository and service ID to the CLI. The CLI
validates that the input is present and locked.

## Catalogue resolution

The resolution order is:

1. Drop repositories with `enable = false`.
2. Group modules by ID.
3. Apply the duplicate policy to each group.
4. Produce a resolved module with `repo`, `id`, `resolvedId`, `name`,
   `optionPath`, `dependencies`, `integration`, `requiresRepositories`,
   `services` and install state.
5. Resolve dependency groups in order. A plain reference is a one-provider
   group; `{ anyOf = [ ... ]; }` is an OR group satisfied by any provider in
   the group. A group with no available provider is an error. Missing
   dependency pages are installed by the install operation. For an OR group,
   install prefers an already installed provider and otherwise installs the
   first available provider in metadata order; it tries the next provider if
   the selected provider would form a cycle.
6. Resolve required repositories. A missing or unlocked repository is an
   error. The widget also requires the repository to be enabled.
7. Return the resolved catalogue to the CLI or GUI.

Dependency references are local IDs or `<repo>:<id>`. A cross-repository
dependency must name its repository. A dependency that is not in the
catalogue never resolves by guessing. `integration` uses the same entry shape
for optional providers, defaults to `[]`, and does not affect install or
removal.

## Meta-modules

A meta-module is a catalogue bundle with no page of its own. It declares
`kind = "meta"` and `members`. Local members are bare IDs. Cross-repository
members use `<repo>:<id>`.

- The effective required repositories are the union of the meta-module's own
  list and every member's list.
- `server-modules ensure` installs missing member pages and their missing
  dependencies.
- `install` on a meta-module runs the ensure operation.
- A meta-module has no page. `reinstall` and `remove` are refused for the
  meta-module; the member pages are reinstalled or removed individually.
- A member page with a matching `backendVersion` is left untouched.
- A meta-module never rewrites a user-edited page unless the user explicitly
  runs `reinstall` on that member page.
- The preview is a dedicated meta-module view that lists the included member
  modules with their name, ID, description, service access information and
  installed state. It does not generate Source, Generated and Rendered tabs per
  member page.

## Reusable modules

A reusable module declares `reusable: true` and a `defaultInstance`. The
widget requires an instance name matching `[a-z][a-z0-9_]*`.

Each instance gets:

- its own page under `modules/00-modules/<name>.nix`;
- its own flake module `server-<name>`;
- its own option namespace `ojuny.<optionPath>.<instance>`;
- its own `ojuny.services.<name>` entry;
- service access entries whose `hostName` `{instance}` placeholder resolves to
  the selected instance.

`name` defaults to `<id>_<instance>`. With duplicate prefixing it becomes
`<repo>_<id>_<instance>`. `optionPath` remains the module's option path.

Two instances of `nginx` are the acceptance case, for example `proxy1` and
`proxy2`.

## Versioning

Three versions have separate jobs:

- `apiVersion` is the repository output schema version. The engine supports one
  version per release. A mismatch fails evaluation.
- `baseContractVersion` is the base option contract a repository requires. The
  engine declares the current value. A higher requirement fails evaluation.
- `backendVersion` is a service's option-shape version. It is recorded in the
  installed page header. `server-modules check` compares it with the locked
  module and reports drift.

A backend option change bumps `backendVersion`. A page with the same version is
never rewritten by install or ensure. A stale page produces a warning during
build and a failing `check`, but the build continues until an option change
makes evaluation fail.

## Lifecycle

### Add a repository

1. Add the flake input.
2. Run `nix flake lock`.
3. Rebuild so the manifest is regenerated.
4. Enable the repository in the widget if it is not the canonical registry.

### Install a module

1. Select a module in the widget or run `server-modules install`.
2. Resolve dependency groups and requirements; for each OR group prefer an
   installed provider or select the first available provider.
3. Install missing dependency pages in dependency order.
4. Render the page from the locked template.
5. Write `modules/00-modules/<name>.nix`.
6. Stage the page with `git add`.
7. Reload the settings session.
8. Enable the service on its page and rebuild.

### Update a repository

1. Run `nix flake update <input>`.
2. Rebuild.
3. Run `server-modules check`.
4. Reinstall pages reported as stale.

### Remove a module

1. Disable the service page.
2. Rebuild.
3. Run `server-modules remove`.
4. Rebuild again.

### Remove a repository

1. Remove installed pages from that repository.
2. Remove the flake input.
3. Run `nix flake lock`.
4. Rebuild.

If pages remain, evaluation fails with the orphaned page assertion.

## Orphaned pages

Every installed page carries a provenance header:

```nix
# @server-module repo=<repo> input=<input> id=<id> rev=<rev> backendVersion=<n>
```

The installed page area `modules/00-modules/` may also contain non-module Nix
files such as `00-page.nix`. The engine and CLI ignore files without the
`@server-module` marker when collecting installed pages; they are never listed
as installed modules or offered for removal. Files that contain the marker with
a malformed header are reported.

The engine compares installed page inputs with the registered inputs and
installed page repositories with the registered repositories. A missing input
or repository fails evaluation with an assertion listing each orphaned file
and the command to remove it. Silent deletion is not allowed.

At build time the engine also checks every installed page's hard dependency
groups against installed pages. A plain dependency needs its page installed;
an `anyOf` group needs at least one provider page installed. Missing
dependency groups fail evaluation with an assertion.

## Trust and security

The flake input is the trust boundary. A module repository cannot be added
through an arbitrary URL field in the widget. The user adds the input, locks
the flake and rebuilds. The widget displays the declared URL, the locked URL
and the locked revision.

The page and backend evaluate with full configuration privileges. The preview
never executes module code. The CLI accepts absolute page store paths from the
locked manifest and rejects path traversal, symlinks, non-`.nix` pages, invalid
IDs and writes outside `modules/00-modules/`. The CLI never writes a backend into
the base.

## Limits

- No repository clone cache.
- No arbitrary module URL entry.
- No signature verification.
- No automatic page migration after a priority or policy change.
- No backend copying.
- No module installation without a registered input.
- No quoted attribute paths for module options.
- No cross-repository dependency by bare ID.
- No silent file removal.
