# Mathematical verification

The expression parser walks a small Python AST and directly constructs SymPy objects. Recognized syntax includes decimal numbers, named symbols, arithmetic, bounded integer powers and selected functions. Decimal tokens become exact rationals. Real-domain constraints are collected while reading the original syntax, before operations can cancel a denominator.

For `(x²−1)/(x−1)=0`, cancellation gives `x+1=0`. The original denominator excludes 1. The solver returns −1 and checks it by substitution. For the same left side equal to 2, the only algebraic candidate is the excluded value 1 and the real solution set is empty. Radical tests include `sqrt(x)=x−2`, which retains 4.

Identity checks simplify the symbolic difference on the common domain. General numerical coincidence does not establish a proof. Antiderivatives are checked by differentiation and displayed with a constant of integration. Restrictions at singularities and disconnected real intervals still matter. Indeterminate symbolic procedures request clarification.

The ellipse derivation starts from two focal distances, justifies squaring and recovers the sign conditions. A unit test expands the key polynomial equality independently. The visualization evaluation checks every sampled point against the normalized ellipse equation with a tolerance of 10⁻¹². Other tests cover rational matrix inverses, first-principles differentiation, complex polynomial roots, alternative answers and removable singularities.

The supported grammar, finite worker budget and selected single-variable domains limit the class of problems that can be verified. No general theorem-proving guarantee is made.
