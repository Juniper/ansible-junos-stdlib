from unittest.mock import MagicMock

from ansible_collections.juniper.device.plugins.module_utils.network.junos.facts.static_routes.static_routes import (
    Static_routesFacts,
)


CONFIG = """
<rpc-reply><configuration><routing-instances>
  <instance>
    <name>blue</name>
    <routing-options>
      <static>
        <route><name>10.0.0.0/24</name><next-hop>192.0.2.1</next-hop><next-hop>192.0.2.2</next-hop></route>
        <route><name>10.0.1.0/24</name><discard/></route>
      </static>
    </routing-options>
  </instance>
  <instance>
    <name>empty</name>
  </instance>
  <instance>
    <name>red</name>
    <routing-options>
      <rib>
        <name>red.inet6.0</name>
        <static><route><name>2001:db8::/64</name><next-hop>2001:db8:1::1</next-hop></route></static>
      </rib>
    </routing-options>
  </instance>
</routing-instances></configuration></rpc-reply>
"""


def test_static_routes_facts_for_routing_instances():
    facts = {"ansible_network_resources": {}}
    Static_routesFacts(MagicMock()).populate_facts(None, facts, data=CONFIG)
    routes = facts["ansible_network_resources"]["static_routes"]

    assert [r["vrf"] for r in routes] == ["blue", "red"]
    blue = routes[0]["address_families"][0]["routes"]
    assert [h["forward_router_address"] for h in blue[0]["next_hop"]] == ["192.0.2.1", "192.0.2.2"]
    assert "next_hop" not in blue[1]
    assert routes[1]["address_families"][0]["afi"] == "ipv6"
