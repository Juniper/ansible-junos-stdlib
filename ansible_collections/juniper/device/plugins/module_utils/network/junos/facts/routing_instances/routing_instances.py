#
# -*- coding: utf-8 -*-
# Copyright 2019 Red Hat
# GNU General Public License v3.0+
# (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
"""
The junos routing_instances fact class
It is in this file the configuration is collected from the device
for a given resource, parsed, and the facts tree is populated
based on the configuration.
"""
from __future__ import absolute_import, division, print_function


__metaclass__ = type

from copy import deepcopy

from ansible.module_utils.common.text.converters import to_bytes
from ansible.module_utils.basic import missing_required_lib
from ansible_collections.ansible.netcommon.plugins.module_utils.network.common import utils

from ansible_collections.juniper.device.plugins.module_utils.network.junos.argspec.routing_instances.routing_instances import (
    Routing_instancesArgs,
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


def _xml_text(value):
    if isinstance(value, dict):
        return value.get("#text")
    return value


class Routing_instancesFacts(object):
    """The junos routing_instances fact class"""

    def __init__(self, module, subspec="config", options="options"):
        self._module = module
        self.argument_spec = Routing_instancesArgs.argument_spec
        spec = deepcopy(self.argument_spec)
        if subspec:
            if options:
                facts_argument_spec = spec[subspec][options]
            else:
                facts_argument_spec = spec[subspec]
        else:
            facts_argument_spec = spec

        self.generated_spec = utils.generate_dict(facts_argument_spec)

    def get_device_data(self, connection, config_filter):
        """
        :param connection:
        :param config_filter:
        :return:
        """
        return connection.get_configuration(filter=config_filter)

    def populate_facts(self, connection, ansible_facts, data=None):
        """Populate the facts for bgp_address_family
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
                        </configuration>
                        """
            data = self.get_device_data(connection, config_filter)

        if isinstance(data, str):
            data = etree.fromstring(
                to_bytes(data, errors="surrogate_then_replace"),
            )
        objs = {}
        resources = data.xpath("configuration/routing-instances")
        for resource in resources:
            if resource is not None:
                xml = self._get_xml_dict(resource)
                objs = self.render_config(self.generated_spec, xml)

        facts = {"routing_instances": []}
        if objs:
            params = utils.validate_config(
                self.argument_spec,
                {"config": objs},
            )

            for cfg in params["config"]:
                facts["routing_instances"].append(utils.remove_empties(cfg))
        ansible_facts["ansible_network_resources"].update(facts)
        return ansible_facts

    def _get_xml_dict(self, xml_root):
        if not HAS_XMLTODICT:
            self._module.fail_json(msg=missing_required_lib("xmltodict"))
        xml_dict = xmltodict.parse(
            etree.tostring(xml_root),
            dict_constructor=dict,
        )
        return xml_dict

    def render_config(self, spec, conf):
        """
        Render config as dictionary structure and delete keys
          from spec for null values

        :param spec: The facts tree, generated from the argspec
        :param conf: The configuration
        :rtype: dictionary
        :returns: The generated config
        """
        routing_instances_config = []

        # Parse facts for routing instances node
        conf = conf.get("routing-instances")

        # Parse routing instances
        for instance in utils.to_list((conf or {}).get("instance")):
            routing_instances_config.append(self.parse_instance(instance))

        return routing_instances_config

    def parse_instance(self, instance):
        """

        :param instance:
        :return:
        """
        instance_dict = {}
        # read instance name
        instance_dict["name"] = instance["name"]

        # read connection-id-advertise
        if "connector-id-advertise" in instance.keys():
            instance_dict["connector_id_advertise"] = True

        # read description
        if instance.get("description"):
            instance_dict["description"] = instance["description"]

        # read instance role
        if instance.get("instance-role"):
            instance_dict["instance_role"] = instance["instance-role"]

        # read instance type
        if instance.get("instance-type"):
            instance_dict["type"] = instance["instance-type"]

        # read interfaces
        if instance.get("interface"):
            interfaces_list = []
            for interface in utils.to_list(instance["interface"]):
                entry = self.parse_interface(interface)
                if "@inactive" in interface or "@active" in interface:
                    entry["active"] = interface.get("@inactive") != "inactive"
                interfaces_list.append(entry)
            instance_dict["interfaces"] = interfaces_list

        if instance.get("service-type"):
            instance_dict["service_type"] = _xml_text(instance["service-type"])
        if instance.get("vtep-source-interface"):
            source = instance["vtep-source-interface"]
            vtep = {"name": _xml_text(source.get("interface-name"))}
            for family in ("inet", "inet6"):
                if family in source:
                    vtep["family"] = family
            instance_dict["vtep_source_interface"] = vtep
        if "vrf-table-label" in instance:
            instance_dict["vrf_table_label"] = True
        if instance.get("vrf-target"):
            target = instance["vrf-target"]
            vrf_target = {"target": _xml_text(target.get("community"))}
            if "auto" in target:
                vrf_target["auto"] = True
            instance_dict["vrf_target"] = vrf_target
        if instance.get("vlans"):
            instance_dict["vlans"] = [
                self._parse_vlan(vlan) for vlan in utils.to_list(instance["vlans"].get("vlan"))
            ]

        # read l2vpn-id
        if instance.get("l2vpn-id"):
            instance_dict["l2vpn_id"] = instance["l2vpn-id"].get("community")

        # read no-irb-layer2-copy
        if "no-irb-layer2-copy" in instance.keys():
            instance_dict["no_irb_layer_2_copy"] = True

        # read no_local_switching
        if "no-local-switching" in instance.keys():
            instance_dict["no_local_switching"] = True

        # read no-vrf-advertise
        if "no-vrf-advertise" in instance.keys():
            instance_dict["no_vrf_advertise"] = True

        # read no_vrf_propagate_ttl
        if "no-vrf-propagate-ttl" in instance.keys():
            instance_dict["no_vrf_propagate_ttl"] = True

        # read qualified_bum_pruning_mode
        if instance.get("qualified-bum-pruning-mode"):
            instance_dict["qualified_bum_pruning_mode"] = True

        # read route-distinguisher
        if instance.get("route-distinguisher"):
            instance_dict["route_distinguisher"] = instance["route-distinguisher"].get("rd-type")

        # read vrf imports
        if instance.get("vrf-import"):
            vrf_imp_lst = []
            vrf_imp = instance.get("vrf-import")

            if isinstance(vrf_imp, list):
                vrf_imp_lst = vrf_imp
            else:
                vrf_imp_lst.append(vrf_imp)
            instance_dict["vrf_imports"] = vrf_imp_lst

        # read vrf exports
        if instance.get("vrf-export"):
            vrf_exp_lst = []
            vrf_exp = instance.get("vrf-export")
            if isinstance(vrf_exp, list):
                vrf_exp_lst = vrf_exp
            else:
                vrf_exp_lst.append(vrf_exp)
            instance_dict["vrf_exports"] = vrf_exp_lst

        if instance.get("routing-options"):
            routing_options = instance.get("routing-options")
            routing_options_list = []
            general = {}
            if "router-id" in routing_options:
                general["router_id"] = _xml_text(routing_options["router-id"])
            if "multipath" in routing_options:
                general["multipath"] = True
            static = routing_options.get("static") or {}
            for route in utils.to_list(static.get("route")):
                entry = {"destination": _xml_text(route["name"])}
                for action in ("discard", "reject"):
                    if action in route:
                        entry["action"] = action
                if "next-hop" in route:
                    entry["next_hop"] = [_xml_text(hop) for hop in utils.to_list(route["next-hop"])]
                if "active" in route or "passive" in route:
                    entry["active"] = "active" in route
                tag = route.get("tag")
                if isinstance(tag, dict) and "metric-value" in tag:
                    tag = tag["metric-value"]
                tag_value = _xml_text(tag)
                if tag_value is not None:
                    entry["tag"] = int(tag_value)
                if "install" in route or "no-install" in route:
                    entry["install"] = "install" in route
                if any(key in entry for key in ("action", "tag", "next_hop", "active", "install")):
                    general.setdefault("static", []).append(entry)
            if general:
                routing_options_list.append(general)
            if isinstance(routing_options.get("rib"), list):
                ribs = routing_options.get("rib")
            else:
                ribs = [routing_options.get("rib")]
            for rib in ribs:
                if not rib:
                    continue
                rib_name = rib.get("name")
                family = "ipv4" if rib_name and ".inet." in rib_name else "ipv6" if rib_name and ".inet6." in rib_name else None
                option = {
                    "name": "rib",
                    "family": family,
                }
                max_prefixes = rib.get("maximum-prefixes")
                if isinstance(max_prefixes, dict):
                    text_value = _xml_text(max_prefixes)
                    threshold_value = _xml_text(max_prefixes.get("threshold"))
                    if text_value is not None:
                        option["maximum_prefixes"] = int(text_value)
                    if threshold_value is not None:
                        option["threshold"] = int(threshold_value)
                elif max_prefixes is not None:
                    option["maximum_prefixes"] = int(_xml_text(max_prefixes))
                    threshold_value = _xml_text(rib.get("threshold"))
                    if threshold_value is not None:
                        option["threshold"] = int(threshold_value)
                teardown_value = _xml_text(rib.get("teardown"))
                if teardown_value is not None and "threshold" not in option:
                    option["threshold"] = int(teardown_value)
                if family:
                    routing_options_list.append(option)
            if routing_options_list:
                instance_dict["routing_options"] = routing_options_list

        # read protocol prefix limits
        if instance.get("protocols"):
            protocols = instance.get("protocols")
            protocol_list = []
            for protocol_name, protocol_cfg in protocols.items():
                if not isinstance(protocol_cfg, dict):
                    continue
                if protocol_name == "evpn":
                    evpn = {}
                    symmetric = protocol_cfg.get("irb-symmetric-routing") or {}
                    if "vni" in symmetric:
                        evpn["irb_symmetric_routing"] = {"vni": _xml_text(symmetric["vni"])}
                    if "ip-prefix-routes" in protocol_cfg:
                        routes = protocol_cfg["ip-prefix-routes"] or {}
                        evpn["ip_prefix_routes"] = {
                            key: _xml_text(routes[key]) for key in ("advertise", "encapsulation", "vni") if key in routes
                        }
                    for key in ("encapsulation", "default-gateway"):
                        if key in protocol_cfg:
                            evpn[key.replace("-", "_")] = _xml_text(protocol_cfg[key])
                    options = protocol_cfg.get("vni-options") or {}
                    if options.get("vni"):
                        evpn["vni_options"] = [
                            {
                                "vni": _xml_text(vni["name"]),
                                "vrf_target": _xml_text((vni.get("vrf-target") or {}).get("community")),
                            }
                            for vni in utils.to_list(options["vni"])
                        ]
                    if evpn:
                        protocol_list.append(dict(name="evpn", **evpn))
                family_cfg = protocol_cfg.get("family")
                if not isinstance(family_cfg, dict):
                    continue
                for family_name, family_cfg2 in family_cfg.items():
                    if not isinstance(family_cfg2, dict):
                        continue
                    for group_name, group_cfg in family_cfg2.items():
                        if not isinstance(group_cfg, dict):
                            continue
                        prefix_limit = group_cfg.get("prefix-limit")
                        if not prefix_limit:
                            continue
                        protocol = {
                            "name": protocol_name,
                            "family": "ipv4" if family_name == "inet" else "ipv6" if family_name == "inet6" else family_name,
                            "group": group_name,
                        }
                        maximum_value = _xml_text(prefix_limit.get("maximum"))
                        if maximum_value is not None:
                            protocol["maximum_prefixes"] = int(maximum_value)
                        teardown_value = _xml_text(prefix_limit.get("teardown"))
                        if teardown_value is not None:
                            protocol["threshold"] = int(teardown_value)
                        protocol_list.append(protocol)
            if protocol_list:
                instance_dict["protocols"] = protocol_list

        # read bridge domains
        if instance.get("bridge-domains"):
            br_domain_lst = []
            br_domains = instance.get("bridge-domains").get("domain")
            if isinstance(br_domains, list):
                for domain in br_domains:
                    br_item = {
                        k.replace("-", "_"): (v if v is not None else True)
                        for k, v in domain.items()
                    }
                    br_domain_lst.append(br_item)
            else:
                br_item = {
                    k.replace("-", "_"): (v if v is not None else True)
                    for k, v in br_domains.items()
                }
                br_domain_lst.append(br_item)
            instance_dict["bridge_domains"] = br_domain_lst

        return utils.remove_empties(instance_dict)

    def _parse_vlan(self, vlan):
        entry = {"name": _xml_text(vlan["name"])}
        for key in ("vlan-id", "l3-interface"):
            if key in vlan:
                entry[key.replace("-", "_")] = _xml_text(vlan[key])
        if vlan.get("interface"):
            entry["interfaces"] = [_xml_text(member["name"]) for member in utils.to_list(vlan["interface"])]
        if vlan.get("vxlan") and "vni" in vlan["vxlan"]:
            entry["vxlan"] = {"vni": _xml_text(vlan["vxlan"]["vni"])}
        return entry

    def parse_interface(self, interface):
        """

        :param instance:
        :return:
        """
        cfg_dict = {}
        cfg_dict["name"] = interface["name"]
        if interface.get("protect-interface"):
            cfg_dict["protect_interface"] = interface.get("protect-interface")

        return cfg_dict
