# Six additional convex cut families in v0.5

GemTrace now provides eleven named procedural cut families. The six additions
are idealized, parameterized constructions. They are not manufacturing diagrams,
grading models, or reproductions of a particular branded cut.

All geometry remains one connected, outward-oriented convex solid with planar
optical facets. Each polygon facet may be represented by several intersection
triangles; triangulation does not create extra optical normals.

## Names and presentation defaults

Every row below uses width 6.5 mm, girdle/width 0.03 and culet/width 0.015.
Angles are reference construction slopes, not the angle of every resulting
facet. `default_cut_parameters(name)` supplies these CLI/viewer defaults.

| CLI name | Description | Length/width | Table | Crown | Pavilion | Corner | Default optical facets |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `oval` | Elliptical brilliant family | 1.45 | 0.58 | 34.5° | 40.75° | Ignored | 74 |
| `pear` | Pointed +Z end and rounded −Z belly | 1.50 | 0.58 | 34.5° | 40.75° | Ignored | 74 |
| `marquise` | Convex lens with two pointed ends | 1.80 | 0.58 | 34.5° | 40.75° | Ignored | 74 |
| `asscher` | Square clipped outline with four crown/pavilion step tiers | 1.00, fixed | 0.64 | 32° | 43° | 0.30 | 74 |
| `baguette` | Rectangular outline with three crown/pavilion step tiers | 2.00 | 0.64 | 32° | 43° | Ignored | 30 |
| `trillion` | Clipped triangular modified brilliant | 0.90 | 0.58 | 34.5° | 40.75° | 0.10 | 38 |

Unused corner values retain the generic value 0.22 in the parameter structure.
Asscher remains square even if a different accepted length ratio is supplied;
the viewer should disable its ratio input, as it does for round cuts. Baguette
has square corners and ignores the corner clipping parameter.

X is width, Z is length and Y points toward the table. Pear and trillion point
toward +Z. Their asymmetric outlines are centred by their bounding boxes; the
shape's volume centroid does not generally coincide with the origin. Asscher's
width and length are equal. The other new outlines obey the requested
length/width ratio, including elongated or compressed experimental variants.

`cut_names()` returns canonical names. Existing `brilliant` and
`round-brilliant` aliases remain valid. The omitted-parameter form
`make_cut(name)` still uses generic `CutParams` values, preserving its original
API behavior; clients wanting the presentation defaults should call
`make_cut(name, default_cut_parameters(name))`.

## Constructions

### Oval

Oval uses the original brilliant half-space construction with an elliptical
outline. It preserves its main, star and lower-girdle facet arrangement while
stretching the Z dimension. The original round, old-European, cushion and
radiant builders are unchanged.

### Pear

The underlying outline is the convex hull of a circular belly and a pointed
end. Before aspect-ratio scaling, the unit belly circle is centred at z=−0.5
and the tip is at z=1.5. Tangent shoulders join the circle at
`(±sqrt(0.75), 0)` in the X/Z plane. The outline spans x=−1…1 and z=−1.5…1.5.
An affine Z scale sets the desired aspect ratio.

Eight main points, including upper shoulder points just below the tangent
contacts, establish normalized support planes. Intermediate girdle points lie
on the outline where adjacent main support coordinates agree. Main, star and
lower-girdle planes then intersect into a convex faceted body. The construction
retains an actual pointed end; it does not apply a nonlinear warp to an existing
mesh, which would make polygon facets nonplanar.

### Marquise

The outline is a convex lens formed by two circular boundaries. In its base
coordinates the half length is 1.8, the half width is 1, each circle radius is
2.12 and its horizontal centre offset is 1.12. A Z stretch supplies the chosen
ratio. The lens has rounded sides and pointed ±Z ends. It uses the same
support-coordinate brilliant-plane method as the pear.

### Asscher and baguette

Both use homothetic stepped outlines. Asscher has eight vertical outline
supports and four crown/pavilion tiers; its square corners are clipped using
the corner parameter. Baguette has four rectangular outline supports and three
tiers on each side of the girdle. Its uncut rectangular corners distinguish it
from the existing emerald family.

Tier slopes increase toward the girdle so their intersection remains convex.
Table and culet planes close the solid. A zero culet produces a single apex
rather than a degenerate polygon.

### Trillion

An isosceles triangular outline is clipped at each corner. The resulting six
outline corners are normalized back to the requested width and length.
Corner support bisectors and intermediate girdle points generate planar main,
star and lower-girdle facets. This is a straight-sided clipped triangular
approximation; it does not model bowed sides or a proprietary faceting design.

Table and clipping parameters are coupled by the available star-facet space.
The default table 0.58/corner 0.10 is valid, as is the tested combination
table 0.65/corner 0.40. An excessively large table at small clipping is rejected
with `Table is too large for this outline's brilliant facet arrangement`.
For example, table 0.88/corner 0.10 is rejected. The generator does not silently
change the table or return a malformed mesh. Other extreme combinations may
remove facets or be rejected, as in the original procedural families.

## Examples

After building the v0.5 executable:

```bash
./build/gemtrace render --cut pear --material diamond --light soft-window \
  --ratio 1.5 --spp 1024 --output renders/local/pear-diamond.png
./build/gemtrace render --cut asscher --material sapphire --light stripboxes \
  --spp 1024 --output renders/local/asscher-sapphire.png
./build/gemtrace render --cut baguette --material ruby --ratio 2.2 \
  --spp 1024 --output renders/local/baguette-ruby.png
./build/gemtrace export --cut trillion --output renders/local/trillion.obj
```

The material, lighting and transport settings remain independent of the cut
name. New shapes use the ordinary mesh/BVH path, so backend restrictions arise
from the selected optical model rather than from these shape names.

## Verification

The expanded geometry suite passes **34,550 checks**. It tests all eleven
families for closed/oriented/connected/convex topology, planar optical facets,
positive volume, requested width/length, axial and internal hits, random
BVH-versus-independent-triangle intersections, cubic scaling and OBJ roundtrips.
For the six new families it additionally covers 30 parameter configurations,
including zero culets, 0.5 mm and 50 mm widths, ratios 0.6 and 3, varied crown and
pavilion slopes, and varied table/girdle/clipping values. Outline checks confirm
pear asymmetry, marquise tip shape, Asscher squareness and rectangular baguette
facets.

The same suite passes host AddressSanitizer and UndefinedBehaviorSanitizer;
leak checking is explicitly disabled. Ten original-family OBJ outputs from
the immutable v0.4.0 archive and the updated generator are byte-identical under
the same compiler/options. They include original parameters and modified
size/aspect/girdle/point-culet parameters. These are concrete regression cases,
not cross-compiler bitwise guarantees.

Exact commands, hashes and outputs are in
[v0.5-cut-results.txt](v0.5-cut-results.txt). Native GPU validation is recorded
separately by the release integration workflow.
