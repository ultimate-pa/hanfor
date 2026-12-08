// Webpack loader for the packages in node_modules: removes their `//# sourceMappingURL=...` comments. The .map files
// they point to are not served by Flask, so the browser's DevTools would request them and get a 404 for each one.
module.exports = function stripSourceMapUrl(source) {
    return source.replace(/^[ \t]*\/\/[#@][ \t]*sourceMappingURL=.*$/gm, '');
};
