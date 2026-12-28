// Where a formula of a line of text may go to the next line, as LaTeX does: after a relation, never
// inside a parenthesis nor before a "dt". MathJax 4 lets the browser cut an inline formula before
// any sign, even inside a parenthesis, and does not rank the cuts; it only obeys "never here"
// (linebreak="nobreak") and "after this sign" (linebreakstyle="after"). A part too long for a phone
// may also be cut after a + or a −, still outside the parentheses.
//
// The filter (ocots/macros.lua) puts this script in the header of the pages and of the slides,
// before MathJax, which calls startup.ready.
(function () {
  var LONG = 16; // the symbols of a part that may be wider than the column of a phone
  var OPEN = 4, CLOSE = 5, BIN = 2, REL = 3; // the classes of TeX, numbered by MathJax

  // The nodes of the line of a formula: MathJax cuts it only there and in a \displaystyle.
  function onTheLine(node) {
    return node.childNodes.flatMap(function (child) {
      return child.isKind("mstyle") || child.isInferred ? onTheLine(child) : [child];
    });
  }
  function symbols(node) {
    if (node.isToken) return node.isKind("mspace") ? 0 : 1;
    // the bounds of a sum and the exponents are narrow
    var small = node.isKind("msub") || node.isKind("msup") || node.isKind("msubsup") ||
      node.isKind("munder") || node.isKind("mover") || node.isKind("munderover");
    return node.childNodes.reduce(function (sum, child, i) {
      return sum + (child ? symbols(child) * (small && i > 0 ? 0.5 : 1) : 0);
    }, 0);
  }
  // +1 for a parenthesis that opens, −1 for one that closes. In TeX, that of \big( is an ordinary
  // symbol: only its character tells it; \mathopen{]} opens whatever its character.
  function parenthesis(node) {
    if (node.texClass === OPEN) return 1;
    if (node.texClass === CLOSE) return -1;
    var text = node.isEmbellished ? node.coreMO().getText() : "";
    return /^[(\[{⟨]$/.test(text) ? 1 : /^[)\]}⟩]$/.test(text) ? -1 : 0;
  }
  function never(node) { node.attributes.set("linebreak", "nobreak"); }
  function after(mo) {
    mo.attributes.unset("linebreak");
    mo.attributes.set("linebreakstyle", "after");
  }

  function chooseBreaks(root) {
    root.setTeXclass(null); // a − after a parenthesis is not a subtraction
    var depth = 0, length = 0, signs = [];
    function endOfPart() {
      if (length > LONG) signs.forEach(after);
      length = 0;
      signs = [];
    }
    root.walkTree(function (node) {
      if (node.isKind("mo") || node.isKind("mspace")) {
        if (node.attributes.get("linebreak") !== "newline") never(node);
      }
    });
    onTheLine(root).forEach(function (node) {
      if (node.isKind("mspace")) { // a \quad separates two formulas
        if (depth === 0 && parseFloat(node.attributes.get("width")) >= 1) {
          node.attributes.unset("linebreak");
          endOfPart();
        }
        return;
      }
      length += symbols(node);
      var side = parenthesis(node);
      if (side !== 0) depth = Math.max(0, depth + side);
      else if (depth === 0 && node.isEmbellished && node.coreMO().texClass === REL) {
        after(node.coreMO());
        endOfPart();
      } else if (depth === 0 && node.isEmbellished && node.coreMO().texClass === BIN) {
        signs.push(node.coreMO());
      }
    });
    endOfPart();
  }

  // MathJax does not look for a cut inside what follows a sign cut "after": x = (a + b) could not
  // be cut after the +, when it groups a + b. Look there too.
  function lookAfterTheSigns(output) {
    var mark = output.markInlineBreaks;
    if (typeof mark !== "function") return;
    output.markInlineBreaks = function (node) {
      mark.call(this, node);
      if (!node) return;
      node.childNodes.forEach(function (child, i) {
        var before = node.childNodes[i - 1];
        if (!before || !before.isEmbellished || !child.isKind("mrow") ||
            !child.attributes.get("data-semantic-added")) return;
        var sign = before.coreMO().attributes;
        if (sign.get("linebreak") === "nobreak" || sign.get("linebreakstyle") !== "after") return;
        this.markInlineBreaks(child);
        if (child.getProperty("process-breaks")) {
          child.setProperty("inline-breaks", true);
          node.parent.setProperty("process-breaks", "true");
        }
      }, this);
    };
  }

  var settings = window.MathJax = window.MathJax || {};
  var startup = settings.startup = settings.startup || {};
  var ready = startup.ready;
  startup.ready = function () {
    if (ready) ready.call(this);
    else MathJax.startup.defaultReady();
    lookAfterTheSigns(MathJax.startup.document.outputJax);
    MathJax.startup.document.inputJax.forEach(function (input) {
      input.postFilters.add(function (args) {
        if (!args.math.display && args.data.root) chooseBreaks(args.data.root);
      });
    });
  };
})();
