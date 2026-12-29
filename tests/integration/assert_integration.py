#!/usr/bin/env python3
"""Assertions for the integration fixture output."""

import argparse
import json
import sys

DOMAIN = "lan"
SERVER_HOST = f"ojuny.{DOMAIN}"
SERVICE_PROTOCOLS = {"http", "https", "tcp", "udp"}
SERVICE_EXPOSES = {"proxy", "direct", "vpn-only", "local"}
SERVICE_AUTHENTICATIONS = {"separate", "integrated", "shared", "none"}
SERVICE_FIELDS = ("name", "hostName", "protocol", "port", "expose", "authentication")
EXPECTED_SERVICES = {
    ("fixture", "fixture-web"): [
        {
            "name": "Fixture Web",
            "hostName": "fixture-web",
            "protocol": "http",
            "port": 18080,
            "expose": "proxy",
            "authentication": "integrated",
        }
    ],
    ("fixture", "fixture-api"): [
        {
            "name": "Fixture API",
            "hostName": "fixture-api",
            "protocol": "http",
            "port": 18081,
            "expose": "direct",
            "authentication": "separate",
        }
    ],
    ("fixture", "fixture-proxy"): [
        {
            "name": "Fixture Proxy",
            "hostName": "fixture-proxy-{instance}",
            "protocol": "http",
            "port": 18090,
            "expose": "proxy",
            "authentication": "separate",
        }
    ],
    ("fixture", "fixture-suite"): [],
}

failures = []


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def check(condition, message):
    if not condition:
        failures.append(message)


def check_service_entry(entry, expected, context):
    check(isinstance(entry, dict), f"{context} service entry is not an object")
    if not isinstance(entry, dict):
        return
    for field in SERVICE_FIELDS:
        check(field in entry, f"{context} service entry missing field {field}")
    name = entry.get("name")
    check(isinstance(name, str) and bool(name.strip()), f"{context} service name is empty")
    host_name = entry.get("hostName")
    check(
        host_name is None or isinstance(host_name, str),
        f"{context} service hostName is {host_name!r}, expected a string or null",
    )
    check(
        entry.get("protocol") in SERVICE_PROTOCOLS,
        f"{context} service protocol is {entry.get('protocol')!r}",
    )
    port = entry.get("port")
    check(
        isinstance(port, int) and not isinstance(port, bool) and port >= 0,
        f"{context} service port is {port!r}",
    )
    check(
        entry.get("expose") in SERVICE_EXPOSES,
        f"{context} service expose is {entry.get('expose')!r}",
    )
    check(
        entry.get("authentication") in SERVICE_AUTHENTICATIONS,
        f"{context} service authentication is {entry.get('authentication')!r}",
    )
    for field, value in expected.items():
        check(entry.get(field) == value, f"{context} service {field} is {entry.get(field)!r}, expected {value!r}")


def check_module_services(module, expected, context):
    services = module.get("services", [])
    check(isinstance(services, list), f"{context} services is not a list")
    if not isinstance(services, list):
        return
    check(
        len(services) == len(expected),
        f"{context} declares {len(services)} service(s), expected {len(expected)}",
    )
    for index, expected_service in enumerate(expected):
        if index >= len(services):
            break
        check_service_entry(services[index], expected_service, f"{context} service[{index}]")


def config_checks(dump, expected, forbidden, forbidden_hosts, forbidden_ports):
    services = dump["services"]
    address = dump["networkAddress"]
    interface = dump["networkInterface"]
    check(interface == "ens18", f"network interface is {interface}, expected facter interface ens18")
    check(dump["networkMode"] == "dhcp", f"fixture network mode is {dump['networkMode']}, expected dhcp")
    check(dump["useDHCP"] is True, "networking.useDHCP is not enabled in dhcp mode")
    check(dump["smartd"] is False, "smartd is enabled by default")
    for name in expected:
        check(name in services, f"service {name} is missing from ojuny.services")
        if name not in services:
            continue
        service = services[name]
        check(service["enable"] is True, f"service {name} is not enabled")
        fqdn = f"{service['hostName']}.ojuny.{DOMAIN}"
        record = f"/{fqdn}/{address}"
        check(record in dump["dns"], f"dnsmasq record missing: {record}")
        if service["expose"] == "proxy":
            check(fqdn in dump["caddy"], f"caddy virtual host missing: {fqdn}")
        if service["expose"] == "direct" and service["port"] > 0:
            ports = dump["firewall"]["interfaces"].get(interface, {}).get("allowedTCPPorts", [])
            check(service["port"] in ports, f"firewall interface {interface} does not open {service['port']} for {name}")
        if service["dashboard"]["enable"]:
            check(
                service["displayName"] in json.dumps(dump["glance"]),
                f"dashboard does not list {service['displayName']}",
            )
    for name in forbidden:
        check(name not in services, f"service {name} is still registered")
    for host in forbidden_hosts:
        fqdn = f"{host}.ojuny.{DOMAIN}"
        check(fqdn not in dump["caddy"], f"caddy virtual host remains: {fqdn}")
        check(
            not any(entry.startswith(f"/{fqdn}/") for entry in dump["dns"]),
            f"dnsmasq record remains: {fqdn}",
        )
    for port in forbidden_ports:
        ports = dump["firewall"]["interfaces"].get(interface, {}).get("allowedTCPPorts", [])
        check(port not in ports, f"firewall interface {interface} still opens {port}")
    for port in (53, 80, 443):
        check(port in dump["firewall"]["allowedTCPPorts"], f"firewall does not open global port {port}")
    check(dump["panel"] is True, "services.nix-web-gui is not enabled")
    check(
        "server-modules" in dump["panelPath"],
        "server-modules is not on the nix-web-gui service PATH",
    )
    check(dump["caddyEnabled"] is True, "services.caddy is not enabled")
    check(dump["dnsEnabled"] is True, "services.dnsmasq is not enabled")
    check(dump["glanceEnabled"] is True, "services.glance is not enabled")
    check(dump["docker"] is True, "virtualisation.docker is not enabled")
    check(dump["containers"] == {}, f"modules declared Docker containers: {dump['containers']}")


def static_checks(dump):
    check(dump["networkInterface"] == "ens18", f"static network interface is {dump['networkInterface']}, expected ens18")
    check(dump["networkMode"] == "static", f"static fixture mode is {dump['networkMode']}")
    check(dump["useDHCP"] is False, "networking.useDHCP is not disabled in static mode")
    check(
        dump["staticAddresses"] == [{"address": "10.20.30.40", "prefixLength": 24}],
        f"static address on {dump['networkInterface']} is {dump['staticAddresses']}",
    )
    check(dump["gateway"] == "10.20.30.1", f"static gateway is {dump['gateway']}")
    for server in ("9.9.9.9", "1.1.1.1"):
        check(server in dump["nameservers"], f"static nameserver missing: {server}")
    check(dump["smartd"] is False, "smartd is enabled by default")


def manifest_checks(manifest):
    check(manifest.get("schemaVersion") == 1, "manifest schemaVersion is not 1")
    check(manifest.get("apiVersion") == 1, "manifest apiVersion is not 1")
    check(manifest.get("baseContractVersion") == 1, "manifest baseContractVersion is not 1")
    check(manifest.get("duplicatePolicy") == "priority", "manifest duplicatePolicy is not priority")
    check(
        manifest.get("serverHost") == SERVER_HOST,
        f"manifest serverHost is {manifest.get('serverHost')!r}, expected {SERVER_HOST!r}",
    )
    repositories = {entry["name"]: entry for entry in manifest.get("repositories", [])}
    for name in ("ojuny-server-modules", "fixture"):
        check(name in repositories, f"manifest repository missing: {name}")
        if name not in repositories:
            continue
        check(repositories[name]["enabled"] is True, f"manifest repository is not enabled: {name}")
        check(bool(repositories[name]["lockedUrl"]), f"manifest repository has no lockedUrl: {name}")
        check(bool(repositories[name]["rev"]), f"manifest repository has no rev: {name}")
    modules = {(entry["repo"], entry["id"]): entry for entry in manifest.get("modules", [])}
    expected_kinds = {
        ("fixture", "fixture-web"): "service",
        ("fixture", "fixture-api"): "service",
        ("fixture", "fixture-proxy"): "reusable",
        ("fixture", "fixture-suite"): "meta",
    }
    for key, kind in expected_kinds.items():
        check(key in modules, f"manifest module missing: {key[0]}:{key[1]}")
        if key not in modules:
            continue
        module = modules[key]
        check(module["kind"] == kind, f"manifest module {key[1]} kind is {module['kind']}, expected {kind}")
        check(isinstance(module.get("dependencies"), list), f"manifest module {key[1]} has no dependencies list")
        check(isinstance(module.get("integration"), list), f"manifest module {key[1]} has no integration list")
        check_module_services(module, EXPECTED_SERVICES[key], f"manifest module {key[1]}")
        if kind == "meta":
            check(bool(module.get("members")), f"manifest meta-module has no members: {key[1]}")
        else:
            check(bool(module.get("page")), f"manifest module has no page: {key[1]}")
            check(bool(module.get("factory")), f"manifest module has no factory: {key[1]}")
    proxy = modules.get(("fixture", "fixture-proxy"), {})
    check(proxy.get("reusable") is True, "fixture-proxy is not reusable in the manifest")
    check(proxy.get("defaultInstance") == "default", "fixture-proxy defaultInstance is not default")
    check(
        modules.get(("fixture", "fixture-api"), {}).get("dependencies")
        == [{"anyOf": ["fixture-web", "fixture-proxy"]}],
        "fixture-api anyOf dependency metadata was not preserved in the manifest",
    )
    check(
        modules.get(("fixture", "fixture-web"), {}).get("integration") == ["fixture-api"],
        "fixture-web integration metadata was not preserved in the manifest",
    )


def catalogue_checks(catalogue):
    check(catalogue.get("duplicatePolicy") == "priority", "catalogue duplicatePolicy is not priority")
    check(
        catalogue.get("serverHost") == SERVER_HOST,
        f"catalogue serverHost is {catalogue.get('serverHost')!r}, expected {SERVER_HOST!r}",
    )
    modules = {(entry["repo"], entry["id"]): entry for entry in catalogue.get("modules", [])}
    for module_id in ("fixture-web", "fixture-api", "fixture-proxy", "fixture-suite"):
        key = ("fixture", module_id)
        check(key in modules, f"catalogue module missing: fixture:{module_id}")
        if key in modules:
            check(isinstance(modules[key].get("dependencies"), list), f"catalogue module {module_id} has no dependencies list")
            check(isinstance(modules[key].get("integration"), list), f"catalogue module {module_id} has no integration list")
            check_module_services(modules[key], EXPECTED_SERVICES[key], f"catalogue module {module_id}")
    check(
        modules.get(("fixture", "fixture-api"), {}).get("dependencies")
        == [{"anyOf": ["fixture-web", "fixture-proxy"]}],
        "catalogue fixture-api anyOf dependency metadata is wrong",
    )
    check(modules.get(("fixture", "fixture-web"), {}).get("installed") is True, "fixture-web is not installed")
    check(modules.get(("fixture", "fixture-api"), {}).get("installed") is True, "fixture-api is not installed")
    check(modules.get(("fixture", "fixture-suite"), {}).get("kind") == "meta", "fixture-suite is not a meta-module")
    check(modules.get(("fixture", "fixture-proxy"), {}).get("reusable") is True, "fixture-proxy is not reusable")


def report_checks(report):
    check(report.get("errors") == 0, f"server-modules check reports {report.get('errors')} error(s)")
    for entry in report.get("reports", []):
        check(entry.get("severity") != "error", f"server-modules check error: {entry.get('message')}")


def orphan_checks(assertions):
    orphaned = [
        entry
        for entry in assertions
        if entry.get("assertion") is False and "is orphaned" in entry.get("message", "")
    ]
    check(bool(orphaned), "no orphaned page assertion was produced")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=None)
    parser.add_argument("--static-config", default=None)
    parser.add_argument("--expect", nargs="*", default=[])
    parser.add_argument("--forbid", nargs="*", default=[])
    parser.add_argument("--forbid-host", nargs="*", default=[])
    parser.add_argument("--forbid-port", nargs="*", type=int, default=[])
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--catalogue", default=None)
    parser.add_argument("--check", default=None)
    parser.add_argument("--orphan-assertions", default=None)
    arguments = parser.parse_args()

    if arguments.config:
        config_checks(
            load(arguments.config),
            arguments.expect,
            arguments.forbid,
            arguments.forbid_host,
            arguments.forbid_port,
        )
    if arguments.static_config:
        static_checks(load(arguments.static_config))
    if arguments.manifest:
        manifest_checks(load(arguments.manifest))
    if arguments.catalogue:
        catalogue_checks(load(arguments.catalogue))
    if arguments.check:
        report_checks(load(arguments.check))
    if arguments.orphan_assertions:
        orphan_checks(load(arguments.orphan_assertions))

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1
    print("assertions passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
