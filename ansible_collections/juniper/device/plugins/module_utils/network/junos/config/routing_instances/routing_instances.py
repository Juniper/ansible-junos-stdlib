#
# -*- coding: utf-8 -*-
# Copyright 2019 Red Hat
# GNU General Public License v3.0+
# (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
"""
The junos_routing_instances class
It is in this file where the current configuration (as dict)
is compared to the provided configuration (as dict) and the command set
necessary to bring the current configuration to it's desired end-state is
created
"""
from __future__ import absolute_import, division, print_function


__metaclass__ = type

from ansible_collections.ansible.netcommon.plugins.module_utils.network.common.cfg.base import (
    ConfigBase,
)
from ansible_collections.ansible.netcommon.plugins.module_utils.network.common.netconf import (
    build_child_xml_node,
    build_root_xml_node,
)
from ansible_collections.ansible.netcommon.plugins.module_utils.network.common.utils import to_list

from ansible_collections.juniper.device.plugins.module_utils.network.junos.facts.facts import (
    Facts,
)
from ansible_collections.juniper.device.plugins.module_utils.network.junos.junos import (
    commit_configuration,
    discard_changes,
    load_config,
    locked_config,
    tostring,
)


class Routing_instances(ConfigBase):
    """
    The junos_routing_instances class
    """

    gather_subset = ["!all", "!min"]

    gather_network_resources = ["routing_instances"]

    def __init__(self, module):
        super(Routing_instances, self).__init__(module)

    def get_routing_instances_facts(self, data=None):
        """Get the 'facts' (the current configuration)

        :rtype: A dictionary
        :returns: The current configuration as a dictionary
        """
        facts, _warnings = Facts(self._module).get_facts(
            self.gather_subset,
            self.gather_network_resources,
            data=data,
        )
        routing_instances_facts = facts["ansible_network_resources"].get(
            "routing_instances",
        )
        if not routing_instances_facts:
            return []
        return routing_instances_facts

    def execute_module(self):
        """Execute the module

        :rtype: A dictionary
        :returns: The result from module execution
        """
        result = {"changed": False}
        state = self._module.params["state"]

        if state in self.ACTION_STATES or state == "purged":
            existing_routing_instances_facts = self.get_routing_instances_facts()
        else:
            existing_routing_instances_facts = {}
        if state == "gathered":
            existing_routing_instances_facts = self.get_routing_instances_facts()
            result["gathered"] = existing_routing_instances_facts
        elif state == "parsed":
            running_config = self._module.params["running_config"]
            if not running_config:
                self._module.fail_json(
                    msg="value of running_config parameter must not be empty for state parsed",
                )
            result["parsed"] = self.get_routing_instances_facts(
                data=running_config,
            )
        elif state == "rendered":
            config_xmls = self.set_config(existing_routing_instances_facts)
            if config_xmls:
                result["rendered"] = config_xmls[0]
            else:
                result["rendered"] = ""

        else:
            diff = None
            config_xmls = self.set_config(existing_routing_instances_facts)
            with locked_config(self._module):
                for config_xml in config_xmls:
                    diff = load_config(self._module, config_xml, [])

                commit = not self._module.check_mode
                if diff:
                    if commit:
                        kwargs = {
                            "comment": self._module.params.get("comment"),
                        }
                        commit_configuration(self._module, **kwargs)
                    else:
                        discard_changes(self._module)
                    result["changed"] = True

                    if self._module._diff:
                        result["diff"] = {"prepared": diff}

            result["commands"] = config_xmls

            changed_routing_instances_facts = self.get_routing_instances_facts()

            result["before"] = existing_routing_instances_facts
            if result["changed"]:
                result["after"] = changed_routing_instances_facts

        return result

    def set_config(self, existing_routing_instances_facts):
        """Collect the configuration from the args passed to the module,
            collect the current configuration (as a dict from facts)

        :rtype: A list
        :returns: the commands necessary to migrate the current configuration
                  to the desired configuration
        """
        want = self._module.params["config"]
        have = existing_routing_instances_facts
        resp = self.set_state(want, have)
        return to_list(resp)

    def set_state(self, want, have):
        """Select the appropriate function based on the state provided

        :param want: the desired configuration as a dictionary
        :param have: the current configuration as a dictionary
        :rtype: A list
        :returns: the commands necessary to migrate the current configuration
                  to the desired configuration
        """
        self.root = build_root_xml_node("routing-instances")
        state = self._module.params["state"]
        if state in ("merged", "replaced", "rendered", "overridden") and not want:
            self._module.fail_json(
                msg="value of config parameter must not be empty for state {0}".format(
                    state,
                ),
            )
        config_xmls = []
        if state == "deleted":
            config_xmls = self._state_deleted(want, have)
        elif state in ("merged", "rendered"):
            config_xmls = self._state_merged(want, have)
        elif state == "replaced":
            config_xmls = self._state_replaced(want, have)
        elif state == "overridden":
            config_xmls = self._state_overridden(want, have)
        for xml in config_xmls:
            self.root.append(xml)
        return tostring(self.root)

    def _state_replaced(self, want, have):
        """The command generator when state is replaced

        :rtype: A list
        :returns: the commands necessary to migrate the current configuration
                  to the desired configuration
        """
        rinst_xml = []
        rinst_xml.extend(self._state_deleted(want, have))
        rinst_xml.extend(self._state_merged(want, have))

        return rinst_xml

    def _state_overridden(self, want, have):
        """The command generator when state is overridden

        :rtype: A list
        :returns: the commands necessary to migrate the current configuration
                  to the desired configuration
        """
        rinst_xml = []
        delete = {"delete": "delete"}
        if have is not None:
            have_rinst = [instance["name"] for instance in have]
            want_rinst = [instance["name"] for instance in want]

            for instance in have_rinst:
                if instance not in want_rinst:
                    rinstance_node = build_root_xml_node("instance")
                    build_child_xml_node(rinstance_node, "name", instance)
                    rinstance_node.attrib.update(delete)
                    rinst_xml.append(rinstance_node)
        rinst_xml.extend(self._state_deleted(want, have))
        rinst_xml.extend(self._state_merged(want, have))

        return rinst_xml

    def _state_merged(self, want, have):
        """The command generator when state is merged

        :rtype: A list
        :returns: the commands necessary to merge the provided into
                  the current configuration
        """
        instance_xml = []
        # Replace and override delete each selected instance before recreating it.
        existing = {item["name"]: item for item in have} if self._module.params["state"] == "merged" else {}
        rinst_node = None
        for instance in want:
            rinst_node = build_root_xml_node("instance")

            # add node routing table-name
            build_child_xml_node(rinst_node, "name", instance["name"])

            # add node connector-id-advertise
            if instance.get("connector_id_advertise"):
                build_child_xml_node(rinst_node, "connector-id-advertise")

            # add node description
            if instance.get("description"):
                build_child_xml_node(
                    rinst_node,
                    "description",
                    instance["description"],
                )

            # add node instance-role
            if instance.get("instance_role"):
                build_child_xml_node(
                    rinst_node,
                    "instance-role",
                    instance["insatnce_role"],
                )

            # add node instance-type
            if instance.get("type"):
                build_child_xml_node(
                    rinst_node,
                    "instance-type",
                    instance["type"],
                )

            # add child node interface
            if instance.get("interfaces"):
                interfaces = instance.get("interfaces")
                for interface in interfaces:
                    int_node = build_child_xml_node(rinst_node, "interface")
                    build_child_xml_node(int_node, "name", interface["name"])
                    if interface.get("active") is not None:
                        attr = "active" if interface["active"] else "inactive"
                        int_node.set(attr, attr)
                    if interface.get("protect_interface"):
                        build_child_xml_node(
                            int_node,
                            "protect-interface",
                            interface["protect_interface"],
                        )

            # add child node bridge-domains
            if instance.get("bridge_domains"):
                br_domains = instance["bridge_domains"]
                for domain in br_domains:
                    br_domain_node = build_child_xml_node(rinst_node, "bridge-domains")
                    domain_node = build_child_xml_node(br_domain_node, "domain")

                    attributes = ["name", "description", "domain_id", "service_id", "vlan_id"]
                    for attr in attributes:
                        if domain.get(attr):
                            build_child_xml_node(domain_node, attr.replace("_", "-"), domain[attr])

                    boolean_attributes = [
                        "enable_mac_move_action",
                        "mcae_mac_flush",
                        "no_irb_layer_2_copy",
                        "no_local_switching",
                    ]
                    for attr in boolean_attributes:
                        if domain.get(attr):
                            build_child_xml_node(domain_node, attr.replace("_", "-"))

            # add node l2vpn-id TODO
            if instance.get("l2vpn_id"):
                build_child_xml_node(
                    rinst_node,
                    "l2vpn-id",
                    instance["l2vpn_id"],
                )

            # add node no-irb-layer2-copy
            if instance.get("no_irb_layer2_copy"):
                build_child_xml_node(rinst_node, "no-irb-layer2-copy")

            # add node no-local-switching
            if instance.get("no_local_switching"):
                build_child_xml_node(rinst_node, "no-local-switching")

            # add node no-vrf-advertise
            if instance.get("no_vrf_advertise"):
                build_child_xml_node(rinst_node, "no-vrf-advertise")

            # add node no-vrf-propagate-ttl
            if instance.get("no_vrf_propagate_ttl"):
                build_child_xml_node(rinst_node, "no-vrf-propagate-ttl")

            # add node qualified-bum-pruning-mode
            if instance.get("qualified_bum_pruning_mode"):
                build_child_xml_node(rinst_node, "qualified-bum-pruning-mode")

            # add node route-distinguisher
            if instance.get("route_distinguisher"):
                rd_instance = build_child_xml_node(
                    rinst_node,
                    "route-distinguisher",
                )
                build_child_xml_node(
                    rd_instance,
                    "rd-type",
                    instance.get("route_distinguisher"),
                )

            if instance.get("routing_options"):
                previous = existing.get(instance["name"], {}).get("routing_options", [])
                self._render_routing_options(rinst_node, instance, previous)

            if instance.get("protocols"):
                self._render_protocols(rinst_node, instance)

            if instance.get("service_type"):
                build_child_xml_node(rinst_node, "service-type", instance["service_type"])
            if instance.get("vtep_source_interface"):
                source = instance["vtep_source_interface"]
                node = build_child_xml_node(rinst_node, "vtep-source-interface")
                if source.get("name"):
                    build_child_xml_node(node, "interface-name", source["name"])
                if source.get("family"):
                    build_child_xml_node(node, source["family"])
            if instance.get("vrf_table_label") is not None:
                attrs = None if instance["vrf_table_label"] else {"delete": "delete"}
                build_child_xml_node(rinst_node, "vrf-table-label", None, attrs)
            if instance.get("vrf_target"):
                target = instance["vrf_target"]
                node = build_child_xml_node(rinst_node, "vrf-target")
                if target.get("target"):
                    build_child_xml_node(node, "community", target["target"])
                if target.get("auto") is not None:
                    build_child_xml_node(node, "auto", None, None if target["auto"] else {"delete": "delete"})
            if instance.get("vlans"):
                self._render_vlans(rinst_node, instance["vlans"])

            # add node vrf-import
            if instance.get("vrf_imports"):
                vrf_imports = instance.get("vrf_imports")
                for vrf in vrf_imports:
                    build_child_xml_node(rinst_node, "vrf-import", vrf)

            # add node vrf-export
            if instance.get("vrf_exports"):
                vrf_exports = instance.get("vrf_exports")
                for vrf in vrf_exports:
                    build_child_xml_node(rinst_node, "vrf-export", vrf)

            if rinst_node is not None:
                instance_xml.append(rinst_node)

        return instance_xml

    def _render_vlans(self, parent, vlans):
        container = build_child_xml_node(parent, "vlans")
        for vlan in vlans:
            node = build_child_xml_node(container, "vlan")
            build_child_xml_node(node, "name", vlan["name"])
            for key in ("vlan_id", "l3_interface"):
                if vlan.get(key) is not None:
                    build_child_xml_node(node, key.replace("_", "-"), vlan[key])
            for name in vlan.get("interfaces") or []:
                interface = build_child_xml_node(node, "interface")
                build_child_xml_node(interface, "name", name)
            if vlan.get("vxlan") and vlan["vxlan"].get("vni") is not None:
                vxlan = build_child_xml_node(node, "vxlan")
                build_child_xml_node(vxlan, "vni", vlan["vxlan"]["vni"])

    def _render_static_route(self, parent, route, previous):
        node = build_child_xml_node(parent, "route")
        build_child_xml_node(node, "name", route["destination"])
        action = route.get("action")
        next_hops = route.get("next_hop")
        delete = {"delete": "delete"}
        if next_hops == []:
            self._module.fail_json(msg="next_hop must contain at least one next hop for {0}".format(route["destination"]))
        if action in ("discard", "reject") and next_hops:
            self._module.fail_json(msg="action {0} is mutually exclusive with next_hop".format(action))
        if action == "active":
            if route.get("active") is False:
                self._module.fail_json(msg="action active conflicts with active=false")
            action = None
            route_active = True
        else:
            route_active = route.get("active")
        if action is not None or next_hops is not None:
            old_action = previous.get("action")
            old_hops = previous.get("next_hop", [])
            if old_action and old_action != action:
                build_child_xml_node(node, old_action, attrib=delete)
            for hop in old_hops:
                if hop not in (next_hops or []):
                    build_child_xml_node(node, "next-hop", hop, delete)
            if action and action != old_action:
                build_child_xml_node(node, action)
            for hop in next_hops or []:
                if hop not in old_hops:
                    build_child_xml_node(node, "next-hop", hop)
        active = route_active
        if active is not None and active != previous.get("active"):
            if previous.get("active") is not None:
                build_child_xml_node(node, "passive" if active else "active", attrib=delete)
            build_child_xml_node(node, "active" if active else "passive")
        if route.get("tag") is not None and route["tag"] != previous.get("tag"):
            tag = build_child_xml_node(node, "tag")
            build_child_xml_node(tag, "metric-value", str(route["tag"]))
        install = route.get("install")
        if install is not None and install != previous.get("install"):
            if previous.get("install") is not None:
                build_child_xml_node(node, "no-install" if install else "install", attrib={"delete": "delete"})
            build_child_xml_node(node, "install" if install else "no-install")
        if len(node) == 1:
            parent.remove(node)

    def _render_routing_options(self, rinst_node, instance, previous):
        routing_options = instance.get("routing_options")
        if not routing_options:
            return

        routing_options_node = build_child_xml_node(rinst_node, "routing-options")
        current = {key: value for option in previous for key, value in option.items()}
        routes = {route["destination"]: route for route in current.get("static", [])}
        for option in routing_options:
            if not option:
                continue
            if option.get("router_id") is not None and option["router_id"] != current.get("router_id"):
                build_child_xml_node(routing_options_node, "router-id", option["router_id"])
            multipath = option.get("multipath")
            if multipath is not None and (
                self._module.params["state"] == "rendered" or multipath != current.get("multipath", False)
            ):
                build_child_xml_node(routing_options_node, "multipath", attrib=None if multipath else {"delete": "delete"})
            if option.get("static"):
                static = build_child_xml_node(routing_options_node, "static")
                for route in option["static"]:
                    self._render_static_route(static, route, routes.get(route["destination"], {}))
                if not len(static):
                    routing_options_node.remove(static)
            if not any(option.get(key) is not None for key in ("family", "name", "maximum_prefixes", "threshold")):
                continue
            family = option.get("family")
            family_name = "inet" if family == "ipv4" else "inet6" if family == "ipv6" else family
            rib_name = option.get("name")
            # A missing name (or the sentinel "rib") means auto-derive the RIB
            # name, which requires a family to build "<instance>.<family>.0".
            if not rib_name or rib_name.lower() == "rib":
                if not family_name:
                    self._module.fail_json(
                        msg="family is required to derive the rib name for routing_options "
                        "in routing-instance {0}".format(instance["name"]),
                    )
                rib_name = "{0}.{1}.0".format(instance["name"], family_name)
            rib_node = build_child_xml_node(routing_options_node, "rib")
            build_child_xml_node(rib_node, "name", rib_name)
            if option.get("maximum_prefixes") is not None:
                max_prefixes_node = build_child_xml_node(rib_node, "maximum-prefixes")
                max_prefixes_node.text = str(option.get("maximum_prefixes"))
                if option.get("threshold") is not None:
                    threshold_node = build_child_xml_node(max_prefixes_node, "threshold")
                    threshold_node.text = str(option.get("threshold"))
        if not len(routing_options_node):
            rinst_node.remove(routing_options_node)

    def _render_protocols(self, rinst_node, instance):
        protocols = instance.get("protocols")
        if not protocols:
            return

        protocols_node = build_child_xml_node(rinst_node, "protocols")
        for protocol in protocols:
            if not protocol:
                continue
            protocol_name = protocol.get("name")
            evpn_keys = ("encapsulation", "default_gateway", "vni_options", "irb_symmetric_routing", "ip_prefix_routes")
            evpn_options = any(protocol.get(key) is not None for key in evpn_keys)
            if evpn_options and protocol_name != "evpn":
                self._module.fail_json(msg="%s require protocol name evpn" % ", ".join(evpn_keys))
            if not protocol_name:
                continue
            protocol_node = build_child_xml_node(protocols_node, protocol_name)
            if evpn_options:
                for key in ("irb_symmetric_routing", "ip_prefix_routes"):
                    if protocol.get(key) is not None:
                        node = build_child_xml_node(protocol_node, key.replace("_", "-"))
                        for field, value in protocol[key].items():
                            if value is not None:
                                build_child_xml_node(node, field, value)
                for key in ("encapsulation", "default_gateway"):
                    if protocol.get(key) is not None:
                        build_child_xml_node(protocol_node, key.replace("_", "-"), protocol[key])
                if protocol.get("vni_options"):
                    options = build_child_xml_node(protocol_node, "vni-options")
                    for entry in protocol["vni_options"]:
                        vni = build_child_xml_node(options, "vni")
                        build_child_xml_node(vni, "name", entry["vni"])
                        if entry.get("vrf_target"):
                            target = build_child_xml_node(vni, "vrf-target")
                            build_child_xml_node(target, "community", entry["vrf_target"])
            family = protocol.get("family")
            if not family:
                if any(protocol.get(key) is not None for key in ("group", "maximum_prefixes", "threshold")):
                    self._module.fail_json(msg="family is required for protocol prefix limits")
                continue
            family_name = "inet" if family == "ipv4" else "inet6" if family == "ipv6" else family
            family_node = build_child_xml_node(protocol_node, "family")
            family_value_node = build_child_xml_node(family_node, family_name)
            group = protocol.get("group") or "any"
            group_node = build_child_xml_node(family_value_node, group)
            prefix_limit_node = build_child_xml_node(group_node, "prefix-limit")
            if protocol.get("maximum_prefixes") is not None:
                build_child_xml_node(prefix_limit_node, "maximum", protocol.get("maximum_prefixes"))
            if protocol.get("threshold") is not None:
                build_child_xml_node(prefix_limit_node, "teardown", protocol.get("threshold"))

    def _state_deleted(self, want, have):
        """The command generator when state is deleted

        :rtype: A list
        :returns: the commands necessary to remove the current configuration
                  of the provided objects
        """
        rinst_xml = []
        existing_rinsts = []
        rinstance_node = None
        delete = {"delete": "delete"}
        if have is not None:
            # get the instances in running config
            # form existing instance list
            for h_rinst in have:
                existing_rinsts.append(h_rinst["name"])

            # Delete target routing-instance
            if want:
                for instance in want:
                    if instance["name"] not in existing_rinsts:
                        continue
                    rinstance_node = build_root_xml_node("instance")
                    build_child_xml_node(
                        rinstance_node,
                        "name",
                        instance["name"],
                    )
                    rinstance_node.attrib.update(delete)
                    rinst_xml.append(rinstance_node)

            else:
                # Delete all the routing-instance
                rinstance_node = build_root_xml_node("instance")
                rinstance_node.attrib.update(delete)
                rinst_xml.append(rinstance_node)

            if rinstance_node is not None:
                rinst_xml.append(rinstance_node)
        return rinst_xml
