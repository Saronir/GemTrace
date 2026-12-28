# Gemstone geometry

The [literature profiles](literature.md#geometry) add a separate 64-facet girdle and explicit projected star length to the paper benchmarks. The renderer, native literature profile and cut searches keep the construction below.

GemTrace generates **idealized, parameterized cuts**. These are original construction models for optical experiments, not scanned stones, standardized cutting diagrams, or a guarantee of commercial cut quality. A specific stone requires its own measured geometry.

## Coordinate and size convention

Coordinates and ray segment lengths are in **millimetres**. Positive **Y** points from the pavilion toward the table; X is the short-axis width and Z is the length axis. The girdle is centred on Y = 0. For a 6.5 mm width and a girdle ratio of 0.03, the vertical girdle thickness is 0.195 mm. The renderer must normalize ray directions for its intersection parameter to represent a physical distance in millimetres.

`diameter_mm` means the full X width, including for nonround cuts. `length_ratio` is the Z length divided by that width. Round and old-European styles remain circular and ignore this ratio. Physical volume is calculated from oriented triangles and reported in mm³; mass or carat estimates additionally require a material density.

## How the facets are constructed

Every procedural model is the intersection of outward half-spaces,

```text
n dot position <= d
```

The constructor finds intersections of triples of planes, keeps vertices inside every half-space, welds coincident vertices, and constructs each surviving polygon on its original plane. Polygon triangulation shares the boundary vertices and preserves a facet ID. Thus a quadrilateral face remains physically flat even though the intersection accelerator uses triangles. Polygon centre vertices are implementation details, not additional optical facets.

The resulting surface is closed, convex, consistently wound, and outward-facing. Construction is performed at a normalized scale, then scaled into millimetres. This keeps the numerical tolerances independent of the chosen gemstone size. The generated mesh is checked before rendering.

| Style | Construction | Facets with the documented example settings |
| --- | --- | ---: |
| `round` | Eightfold brilliant construction: 1 table, 8 stars, 8 crown mains, 16 upper girdle facets, 8 pavilion mains, 16 lower girdle facets, 16 girdle facets, and 1 culet | 74 |
| `old-european` | Same eightfold crown structure, with shorter lower-girdle facets; its usual appearance also depends on the smaller table, taller crown and larger culet selected by the CLI | 74 |
| `emerald` | Clipped rectangular outline, three crown steps and three pavilion steps, table and culet | 58 |
| `cushion` | Brilliant-style facets on a superellipse of exponent 3.5, stretched by `length_ratio` | 74 |
| `radiant` | Brilliant-style superellipse of exponent 6, with four additional vertical corner-clipping planes | 70 |

Counts include girdle facets and the culet, and can change when a plane becomes redundant or the culet is reduced to a point. A zero-size culet is supported and removes the finite culet facet. The radiant and cushion models represent families of shapes; they do not reproduce every facet pattern sold under those names.

The round crown construction puts table vertices on a scaled eight-vertex ring and star tips at intersections of adjacent crown-main planes. Upper- and lower-girdle planes introduce genuine changes in surface normal. The emerald tiers use different slopes so the steps have different orientations; drawing coplanar subdivisions would not produce optical steps.

## Parameters

| `CutParams` field | Meaning | Accepted range |
| --- | --- | --- |
| `diameter_mm` | Full X width in mm | 0.01 to 10000 |
| `length_ratio` | Z/X dimension ratio for elongated styles | 0.5 to 3 |
| `table_ratio` | Table-ring scale relative to the girdle in the construction | 0.10 to 0.88 |
| `crown_angle_deg` | Crown-main angle for round cuts; short-axis slope reference for nonround cuts | 5° to 75° |
| `pavilion_angle_deg` | Pavilion-main angle for round cuts; short-axis slope reference for nonround cuts | 5° to 80° |
| `girdle_ratio` | Vertical girdle thickness divided by full X width | 0.001 to 0.20 |
| `culet_ratio` | Culet scale in the pavilion construction | 0 to 0.25, smaller than table ratio |
| `lower_half_ratio` | Projected girdle-to-centre fraction on brilliant families | 0.25 to 0.90 |
| `corner_ratio` | Corner clip distance divided by full X width, emerald and radiant only | 0.02 to 0.45 |

Angles are not a claim that every facet in a nonround cut has the same angle. In the emerald model, the three crown slopes multiply the reference tangent by 0.55, 1.00 and 1.525. The pavilion factors are 0.65, 1.00 and 1.56. The tiers are parallel to the outline and are scaled about the centre.

The constructor always honours the supplied parameters; it does not silently replace them with style defaults. Extremely large tables may not fit the selected brilliant facet construction. Such combinations produce a descriptive exception instead of an invalid mesh. All parameters must be finite.

## Lower halves and culet

Looking down the table, follow a ray from a girdle junction to the centre. A lower half of 0.60 puts the junction of two lower halves and the adjacent pavilion mains 60% of the way along that radius. The remaining radius is 40%. The junction lies on both main planes. The new lower facets pass through that junction and the adjacent girdle edges. Changing this value changes the actual mesh and all subsequent ray intersections.

The culet plane independently truncates the pavilion tip. Use `--culet 0` for a point. If the culet reaches the lower-half junction, the constructor rejects the combination, and the optimizer records an exclusion. Neither control rescales the table or the width. These ratios are construction coordinates for an idealized model.

Old European defaults to 0.54. Round, cushion, radiant, oval, pear and marquise default to 0.70. These reproduce the v0.8.0 facet planes. Emerald, Asscher, baguette and trillion use other pavilion constructions and reject an explicit lower half setting or active lower half span. Imported OBJ meshes retain their supplied geometry.

## OBJ import and export

`load_obj` accepts a **single, closed, convex solid** with positions in millimetres. It supports positive indices, negative indices relative to the vertices defined so far, and slash-form face references such as `f 1/2/3 4/5/6 7/8/9`. Texture coordinates and vertex normals are ignored: polished facets use geometric face normals. Position records may contain three coordinates or an optional fourth homogeneous coordinate. Vertex-colour extensions are rejected rather than being mistaken for scale factors.

Faces may be triangles or convex planar polygons. Nonplanar polygons must be explicitly triangulated before import, and concave polygons are rejected. Material libraries and textures do not supply optical materials to GemTrace. A globally inverted but otherwise consistently oriented mesh is flipped automatically. Mixed winding, open edges, nonmanifold edges, zero-area triangles, disconnected shells, and nonconvex solids are rejected.

Convex-only import is deliberate in this version. It lets the single-solid renderer use unambiguous entry/exit transitions and prevents self-intersections or nested shells from being accepted as an ordinary transparent stone. The validator checks that every vertex lies on the interior side of every oriented face plane. Its convexity check is quadratic in mesh size, which is appropriate for low-polygon gemstone facets; it is not intended for million-triangle scans.

Export writes triangle faces at full double precision and groups triangles by `gemtrace_facet_N`. Re-import recognizes those group names and preserves the original facet IDs. The round-trip tests check both physical volume and facet counts. Other OBJ group names do not imply a single physical facet.

## Intersection acceleration and checks

The BVH owns its triangle data, so it does not depend on the lifetime of the original mesh. It uses median centroid splits, axis-aligned bounds and leaves of at most four triangles. Intersections are two-sided; the outward normal is retained and `front_face` records whether the ray approaches the outside of the surface.

`test_geometry` now checks all eleven cuts for topology, volume, dimensions,
facet planarity and inside/outside behaviour. Random-ray BVH queries are compared
with an independent plane-and-edge triangle implementation. The suite checks
cubic volume scaling, OBJ round trips and negative indices, and rejection of
invalid geometry. The six new constructions, their varied-parameter checks
and exact legacy-export comparisons are documented in
[cuts-v0.5.md](cuts-v0.5.md). These checks establish the implemented geometry
and accelerator behaviour; they are not a validation of a commercial design.
