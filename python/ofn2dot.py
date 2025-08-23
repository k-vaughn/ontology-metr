import os
from rdflib import Graph, RDF, RDFS, OWL, XSD, URIRef
from graphviz import Digraph
from funowl.converters.functional_converter import to_python
from collections import defaultdict

# Determine paths relative to the script location
script_dir = os.path.dirname(__file__)
ofn_path = os.path.join(script_dir, "..", "docs", "metr.ofn")
diagrams_dir = os.path.join(script_dir, "..", "docs", "diagrams")

# Check if OFN file exists
if not os.path.exists(ofn_path):
    raise FileNotFoundError(f"OFN file not found at {ofn_path}")

# Ensure output directory exists
os.makedirs(diagrams_dir, exist_ok=True)

# Load OFN ontology and convert to RDF graph
try:
    ont_doc = to_python(ofn_path)
    g = Graph()
    ont_doc.to_rdf(g)
    print(f"Loaded ontology with {len(g)} triples")
    if len(g) == 0:
        raise ValueError("RDF graph is empty after loading ontology")
except Exception as e:
    raise RuntimeError(f"Failed to load or parse ontology from {ofn_path}: {str(e)}")

# Dynamically set default namespace from ontology IRI
try:
    ns = str(ont_doc.ontology.iri) if ont_doc.ontology and ont_doc.ontology.iri else None
except AttributeError:
    ns = None
if not ns:
    print("Warning: No ontology IRI found in OFN file; using fallback namespace")
    ns = "https://isotc204.org/ontologies/ofn/transport/metr"
print(f"Using default namespace: {ns}")

# Use prefixes directly from metr.ofn due to funowl prefixDeclarations issue
prefixes = {
    "https://isotc204.org/ontologies/ofn/transport/metr#": "",
    "http://purl.org/dc/elements/1.1/": "dc:",
    "https://www.opengis.net/ont/geosparql#": "geo:",
    "http://www.w3.org/2002/07/owl#": "owl:",
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf:",
    "http://www.w3.org/XML/1998/namespace": "xml:",
    "http://www.w3.org/2001/XMLSchema#": "xsd:",
    "https://standards.iso.org/iso-iec/5087/-2/ed-1/en/ontology/Code#": "code:",
    "http://www.w3.org/2000/01/rdf-schema#": "rdfs:",
    "http://www.w3.org/2004/02/skos/core#": "skos:",
    "https://www.w3.org/2006/time#": "time:",
    "http://purl.org/vocab/vann/": "vann:",
    "http://purl.org/dc/terms/": "terms:",
    "https://schema.org/": "schema:",
    "https://standards.iso.org/iso-iec/5087/-1/ed-1/en/ontology/GenericProperties#": "genProp:",
    "http://protege.stanford.edu/ontologies/metadata#": "protege:",
    "http://www.w3.org/2003/g/data-view#": "data-view:",
    "https://standards.iso.org/iso-iec/5087/-1/ed-1/en/ontology/Mereology#": "partwhole:",
    "https://isotc204.org/25965/transport/transportnetwork#": "transportnetwork:"
}
print(f"Using prefixes from metr.ofn: {prefixes}")

def get_qname(uri):
    str_uri = str(uri)
    normalized_uri = str_uri.rstrip('/')
    for base, pref in prefixes.items():
        normalized_base = base.rstrip('/')
        if normalized_uri.startswith(normalized_base):
            local_name = normalized_uri[len(normalized_base):]
            if local_name.startswith('/'):
                local_name = local_name[1:]
            return pref + local_name
    print(f"Warning: No prefix found for URI: {str_uri}")
    return str_uri

def is_abstract(cls, g):
    # Try default namespace for abstract property; fallback to protege if not found
    abstract = g.value(cls, URIRef(ns + "abstract"))
    if abstract is None:
        abstract = g.value(cls, URIRef("http://protege.stanford.edu/ontologies/metadata#abstract"))
    return abstract is not None and str(abstract).lower() == "true"

def get_id(qname):
    if ':' in qname:
        prefix, local = qname.split(':', 1)
        return prefix + '_' + local
    return qname

def get_all_class_superclasses(cls, g):
    direct_supers = set()
    for super_cls in g.objects(cls, RDFS.subClassOf):
        if (super_cls, RDF.type, OWL.Class) in g or str(super_cls).startswith(ns):
            direct_supers.add(super_cls)
    all_supers = set(direct_supers)
    for sup in direct_supers:
        all_supers.update(get_all_class_superclasses(sup, g))
    return all_supers

# Extract classes
classes = set(g.subjects(RDF.type, OWL.Class)) - {OWL.Thing}
print(f"Found {len(classes)} classes in ontology")
if not classes:
    print("No classes found with RDF.type OWL.Class")
else:
    print("Classes found:", [str(cls) for cls in classes])

# Filter classes by namespace
local_classes = [cls for cls in classes if str(cls).startswith(ns)]
print(f"Filtered to {len(local_classes)} local classes in namespace {ns}")
if local_classes:
    print("Local classes:", [get_qname(cls) for cls in local_classes])

processed_count = 0
errors = []
abstract_map = {}

for cls in local_classes:
    cls_name = get_qname(cls)
    abstract_map[cls_name] = is_abstract(cls, g)

for name, is_abs in abstract_map.items():
    print(f"{name}: abstract={is_abs}")

def fmt_title(name: str) -> str:
    return f"<B><I>{name}</I></B>" if abstract_map.get(name, False) else f"<B>{name}</B>"

PATTERN_CLS = URIRef(ns + "ITSPatternThing")
def is_descendant_of(cls_uri, ancestor_uri, g):
    if cls_uri == ancestor_uri:
        return True
    try:
        return ancestor_uri in get_all_class_superclasses(cls_uri, g)
    except RecursionError:
        return False

for cls in local_classes:
    cls_name = get_qname(cls)
    if is_descendant_of(cls, PATTERN_CLS, g):
        print(f"Skipping class {cls_name} (descendant of ITSPatternThing)")
        continue
    cls_id = get_id(cls_name)
    print(f"Processing class: {cls_name}")

    try:
        dot = Digraph(
            comment=f"Diagram for {cls_name}",
            format="svg",
            graph_attr={"overlap": "false", "splines": "true", "rankdir": "TB"},
            node_attr={"shape": "none", "fontsize": "12", "fontname": "Arial", "margin": "0"},
            edge_attr={"fontsize": "10", "fontname": "Arial"}
        )

        # Define superclasses
        superclasses = set()
        for super_cls in g.objects(cls, RDFS.subClassOf):
            if (super_cls, RDF.type, OWL.Class) in g or str(super_cls).startswith(ns):
                superclasses.add(get_qname(super_cls))
        for sup in sorted(superclasses):
            sup_id = get_id(sup)
            dot.node(sup_id, label=f'<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="1"><TR><TD BGCOLOR="lightgray" ALIGN="CENTER">{fmt_title(sup)}</TD></TR></TABLE>>', margin="0")

        # Define main class
        with dot.subgraph() as main_group:
            main_group.attr(rank='max')
            data_props = defaultdict(list)
            for restriction in g.objects(cls, RDFS.subClassOf):
                if (restriction, RDF.type, OWL.Restriction) in g:
                    prop = g.value(restriction, OWL.onProperty)
                    if prop and (prop, RDF.type, OWL.DatatypeProperty) in g:
                        prop_name = get_qname(prop)
                        range_type = g.value(prop, RDFS.range) or XSD.string
                        range_name = get_qname(range_type).split(":")[-1]
                        qualified_card = g.value(restriction, OWL.qualifiedCardinality)
                        min_qualified_card = g.value(restriction, OWL.minQualifiedCardinality)
                        max_qualified_card = g.value(restriction, OWL.maxQualifiedCardinality)
                        all_values_from = g.value(restriction, OWL.allValuesFrom)
                        restrictions = []
                        if qualified_card:
                            restrictions.append(f"exactly {qualified_card}")
                        if min_qualified_card:
                            restrictions.append(f"min {min_qualified_card}")
                        if max_qualified_card:
                            restrictions.append(f"max {max_qualified_card}")
                        if all_values_from:
                            restrictions.append("only")
                        restriction_str = f"«{', '.join(restrictions)}»" if restrictions else ""
                        data_props[prop_name].append((restriction_str, range_name))

            attributes = []
            for prop_name, restrictions in sorted(data_props.items()):
                all_restrictions = []
                range_names = set()
                for restriction_str, range_name in restrictions:
                    if restriction_str:
                        all_restrictions.append(restriction_str.strip())
                    range_names.add(range_name)
                range_name = range_names.pop() if range_names else "string"
                restriction_label = ", ".join(sorted(set(r.strip('«»') for r in all_restrictions))) if all_restrictions else ""
                attribute = f"{prop_name}: {range_name}"
                if restriction_label:
                    attribute = f"{attribute} «{restriction_label}»"
                attributes.append(attribute)

            attributes_html = "".join(f'<TR><TD ALIGN="LEFT">{prop}</TD></TR>' for prop in attributes)
            main_label = f'<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="1"><TR><TD BGCOLOR="lightgray" ALIGN="CENTER" PORT="e">{fmt_title(cls_name)}</TD></TR>{attributes_html}</TABLE>>'
            main_group.node(cls_id, main_label, margin="0")

        # Define associated classes
        associated_classes = set()
        for restriction in g.objects(cls, RDFS.subClassOf):
            if (restriction, RDF.type, OWL.Restriction) in g:
                prop = g.value(restriction, OWL.onProperty)
                if prop and (prop, RDF.type, OWL.ObjectProperty) in g:
                    on_class = g.value(restriction, OWL.onClass)
                    if on_class:
                        on_class_qn = get_qname(on_class)
                        if on_class_qn != cls_name:
                            associated_classes.add(on_class_qn)
                    all_values_from = g.value(restriction, OWL.allValuesFrom)
                    if all_values_from:
                        union_collection = g.value(all_values_from, OWL.unionOf)
                        if union_collection and union_collection != RDF.nil:
                            current = union_collection
                            while current != RDF.nil:
                                first = g.value(current, RDF.first)
                                if first:
                                    member_qn = get_qname(first)
                                    if member_qn != cls_name:
                                        associated_classes.add(member_qn)
                                current = g.value(current, RDF.rest)
                        else:
                            all_qn = get_qname(all_values_from)
                            if all_qn != cls_name:
                                associated_classes.add(all_qn)
                    some_values_from = g.value(restriction, OWL.someValuesFrom)
                    if some_values_from:
                        some_qn = get_qname(some_values_from)
                        if some_qn != cls_name:
                            associated_classes.add(some_qn)

        with dot.subgraph(name='cluster_associated') as associated_cluster:
            associated_cluster.attr(style='invis', label='')
            associated_cluster.node('Invis', label='<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="1"><TR><TD></TD></TR></TABLE>>', style='invis', margin="0")
            for assoc in sorted(associated_classes):
                assoc_id = get_id(assoc)
                associated_cluster.node(assoc_id, label=f'<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="1"><TR><TD BGCOLOR="lightgray" ALIGN="CENTER">{fmt_title(assoc)}</TD></TR></TABLE>>', margin="0")

        # Define generalization relationships
        for sup in sorted(superclasses):
            sup_id = get_id(sup)
            dot.edge(cls_id, sup_id, arrowhead="onormal", style="solid")

        # Define invisible association
        dot.edge(cls_id, 'Invis', style="invis")

        # Define object property associations
        combined = defaultdict(dict)
        for restriction in g.objects(cls, RDFS.subClassOf):
            if (restriction, RDF.type, OWL.Restriction) in g:
                prop = g.value(restriction, OWL.onProperty)
                if prop and (prop, RDF.type, OWL.ObjectProperty) in g:
                    prop_name = get_qname(prop)
                    is_inherited = any(
                        any(
                            g.value(rest, OWL.onProperty) == prop
                            for rest in g.objects(sup, RDFS.subClassOf)
                            if (rest, RDF.type, OWL.Restriction) in g
                        )
                        for sup in get_all_class_superclasses(cls, g)
                    )
                    style = "dashed" if is_inherited else "solid"
                    target_id = None
                    label_part = None
                    is_union = False
                    union_members = None
                    reflexive = False
                    target_qname = None

                    qualified_card = g.value(restriction, OWL.qualifiedCardinality)
                    min_qualified_card = g.value(restriction, OWL.minQualifiedCardinality)
                    max_qualified_card = g.value(restriction, OWL.maxQualifiedCardinality)
                    on_class = g.value(restriction, OWL.onClass)
                    if (qualified_card or min_qualified_card or max_qualified_card) and on_class:
                        target_qname = get_qname(on_class)
                        target_id = get_id(target_qname)
                        if qualified_card:
                            label_part = f"exactly {qualified_card}"
                        elif min_qualified_card:
                            label_part = f"min {min_qualified_card}"
                        elif max_qualified_card:
                            label_part = f"max {max_qualified_card}"

                    all_values_from = g.value(restriction, OWL.allValuesFrom)
                    if all_values_from:
                        target = all_values_from
                        union_collection = g.value(target, OWL.unionOf)
                        if union_collection and union_collection != RDF.nil:
                            members = []
                            current = union_collection
                            while current != RDF.nil:
                                first = g.value(current, RDF.first)
                                if first:
                                    members.append(get_qname(first))
                                current = g.value(current, RDF.rest)
                            if members:
                                members.sort()
                                union_id = f"Union_{get_id(prop_name)}"
                                target_id = union_id
                                is_union = True
                                union_members = members
                        else:
                            target_qname = get_qname(target)
                            if target_qname != cls_name:
                                target_id = get_id(target_qname)
                            else:
                                reflexive = True
                                target_id = cls_id
                        label_part = "only"

                    some_values_from = g.value(restriction, OWL.someValuesFrom)
                    if some_values_from:
                        target = some_values_from
                        target_qname = get_qname(target)
                        if target_qname != cls_name:
                            target_id = get_id(target_qname)
                        else:
                            reflexive = True
                            target_id = cls_id
                        label_part = "some"

                    if target_id is not None and label_part is not None:
                        key = (prop_name, target_id)
                        if 'label_parts' not in combined[key]:
                            combined[key]['label_parts'] = []
                        combined[key]['label_parts'].append(label_part)
                        combined[key]['style'] = style
                        combined[key]['prop_name'] = prop_name
                        combined[key]['target_id'] = target_id
                        combined[key]['is_union'] = is_union
                        combined[key]['union_members'] = union_members if is_union else None
                        combined[key]['target_qname'] = target_qname

        prev = 'Invis'
        for assoc in sorted(associated_classes):
            assoc_id = get_id(assoc)
            dot.edge(prev, assoc_id, style="invis")
            prev = assoc_id

        for key, data in combined.items():
            prop_name = data['prop_name']
            target_id = data['target_id']
            style = data['style']
            label_parts = data['label_parts']
            label = f"«{', '.join(sorted(label_parts))}»\\nonProperty: {prop_name}" if label_parts else f"onProperty: {prop_name}"
            if data['is_union']:
                union_id = target_id
                members = data['union_members']
                union_label = f'«unionOf»<BR/>[{ " or ".join(members) }]'
                dot.node(union_id, f'<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="1" BGCOLOR="lightyellow"><TR><TD ALIGN="CENTER">{union_label}</TD></TR></TABLE>>', margin="0")
                for member in members:
                    assoc_id = get_id(member)
                    dot.edge(union_id, assoc_id, style="dotted", label="member", arrowhead="normal")
            if data['reflexive']:
                dot.edge(cls_id, cls_id, label=label, style=style)
            else:
                dot.edge(cls_id, target_id, label=label, style=style, arrowhead="normal")

        # Save DOT file and render SVG
        dot_file = os.path.join(diagrams_dir, f"{cls_name}.dot")
        stem = os.path.join(diagrams_dir, cls_name)
        dot.save(dot_file)
        dot.render(stem, cleanup=False)
        dot.render(stem, format='png', cleanup=False)
        processed_count += 1

    except Exception as e:
        errors.append(f"Error processing {cls_name}: {str(e)}")

print(f"Total processed classes: {processed_count}")
if errors:
    print("Errors occurred:")
    for err in errors:
        print(err)