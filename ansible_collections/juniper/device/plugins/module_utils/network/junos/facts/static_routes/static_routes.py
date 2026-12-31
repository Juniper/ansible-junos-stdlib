#
# -*- coding: utf-8 -*-
# Copyright 2019 Red Hat
# GNU General Public License v3.0+
# (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
"""
The junos static_routes fact class
It is in this file the configuration is collected from the device
for a given resource, parsed, and the facts tree is populated
based on the configuration.
"""
from __future__ import absolute_import, division, print_function


__metaclass__ = type

from copy import deepcopy

from ansible.module_utils.common.text.converters import to_bytes
from ansible_collections.ansible.netcommon.plugins.module_utils.network.common import utils

from ansible_collections.juniper.device.plugins.module_utils.network.junos.argspec.static_routes.static_routes import (
    Static_routesArgs,
)


try:
    from lxml import etree

    HAS_LXML = True
except ImportError:
    HAS_LXML = False
try:
    import xmltodict

    HAS_XMLTODICT = True
except ImportError:
    HAS_XMLTODICT = False


class Static_routesFacts(object):
    """The junos static_routes fact class"""

    def __init__(self, module, subspec="config", options="options"):
        self._module = module
        self.argument_spec = Static_routesArgs.argument_spec
        spec = deepcopy(self.argument_spec)
        if subspec:
            if options:
                facts_argument_spec = spec[subspec][options]
            else:
                facts_argument_spec = spec[subspec]
        else:
            facts_argument_spec = spec

        self.generated_spec = utils.generate_dict(facts_argument_spec)

    def populate_facts(self, connection, ansible_facts, data=None):
        """Populate the facts for static_routes
        :param connection: the device connection
        :param ansible_facts: Facts dictionary
        :param data: previously collected conf
        :rtype: dictionary
        :returns: facts
        """
        if not HAS_LXML:
            self._module.fail_json(msg="lxml is not installed.")
        if not HAS_XMLTODICT:
            self._module.fail_json(msg="xmltodict is not installed.")

        if not data:
            config_filter = """
                <configuration>
                  <routing-instances/>
                  <routing-options/>
                </configuration>
                """
            data = connection.get_configuration(filter=config_filter)

        if isinstance(data, str):
            data = etree.fromstring(
                to_bytes(data, errors="surrogate_then_replace"),
            )

        resources = data.xpath("configuration/routing-options")
        vrf_resources = data.xpath("configuration/routing-instances/instance")
        resources.extend(vrf_resources)

        objs = []
        for resource in resources:
            if resource is not None:
                xml = self._get_xml_dict(resource)
                obj = self.render_config(self.generated_spec, xml)
                if obj:
                    objs.append(obj)

        facts = {"static_routes": []}
        if objs:
            params = utils.validate_config(
                self.argument_spec,
                {"config": objs},
            )
            for cfg in params["config"]:
                facts["static_routes"].append(utils.remove_empties(cfg))
        ansible_facts["ansible_network_resources"].update(facts)
        return ansible_facts

    def _get_xml_dict(self, xml_root):
        xml_dict = xmltodict.parse(
            etree.tostring(xml_root),
            dict_constructor=dict,
        )
        return xml_dict

    def _create_route_dict(self, afi, route_path):
        routes_dict = {"afi": afi, "routes": []}
        if isinstance(route_path, dict):
            route_path = [route_path]
        for route in route_path:
            route_dict = {}
            route_dict["dest"] = route["name"]
            if route.get("metric"):
                route_dict["metric"] = route["metric"]["metric-value"]
            # discard/reject routes have no next-hop, ECMP routes have a list of them
            next_hops = route.get("next-hop") or []
            if not isinstance(next_hops, list):
                next_hops = [next_hops]
            route_dict["next_hop"] = [{"forward_router_address": hop} for hop in next_hops]
            routes_dict["routes"].append(route_dict)
        # sort routes for deterministic ordering, independent of device return order
        routes_dict["routes"] = sorted(routes_dict["routes"], key=lambda r: r["dest"])
        return routes_dict

    def render_config(self, spec, conf):
        """
        Render config as dictionary structure and delete keys
          from spec for null values

        :param spec: The facts tree, generated from the argspec
        :param conf: The configuration
        :rtype: dictionary
        :returns: The generated config
        """
        config = deepcopy(spec)
        routes = []
        config["address_families"] = []

        if conf.get("routing-options"):
            if conf["routing-options"].get("rib"):
                if conf["routing-options"].get("rib").get("name") == "inet6.0":
                    if conf["routing-options"].get("rib").get("static"):
                        route_path = conf["routing-options"]["rib"]["static"].get("route")
                        routes.append(
                            self._create_route_dict("ipv6", route_path),
                        )
            if conf["routing-options"].get("static"):
                route_path = conf["routing-options"]["static"].get("route")
                routes.append(self._create_route_dict("ipv4", route_path))

        instance = conf.get("instance")
        if instance:
            options = instance.get("routing-options") or {}
            # an instance can have several ribs, or none at all
            ribs = options.get("rib") or []
            if isinstance(ribs, dict):
                ribs = [ribs]
            for rib in ribs:
                if rib.get("name") == instance["name"] + ".inet6.0" and rib.get("static"):
                    route_path = rib["static"].get("route", [])
                    routes.append(self._create_route_dict("ipv6", route_path))
            if options.get("static"):
                route_path = options["static"].get("route", [])
                routes.append(self._create_route_dict("ipv4", route_path))
            if routes:
                config["vrf"] = instance["name"]
        config["address_families"].extend(routes)
        return utils.remove_empties(config)
