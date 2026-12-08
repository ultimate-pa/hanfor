const webpack = require('webpack');
const path = require("path");
const fs = require('fs');
const MiniCssExtractPlugin = require("mini-css-extract-plugin");

// Determine mode from the --mode flag passed by webpack-cli
const modeArg = process.argv.find((a, i) => process.argv[i - 1] === '--mode' && (a === 'production' || a === 'development'));
const NODE_ENV = modeArg || 'development';

// All stylesheets are bundled into this single CSS file, which templates/layout.html links on every page
// (in development and production builds alike). Import CSS/SCSS only from js/layout-globals.js.
const GLOBAL_CSS = 'layout_globals.css';

// Fails the build if any other entry emits a CSS file: nothing would link it, so its styles would silently be missing.
class OnlyGlobalCssPlugin {
    apply(compiler) {
        compiler.hooks.thisCompilation.tap('OnlyGlobalCssPlugin', compilation => {
            compilation.hooks.processAssets.tap(
                { name: 'OnlyGlobalCssPlugin', stage: webpack.Compilation.PROCESS_ASSETS_STAGE_REPORT },
                assets => {
                    const stray = Object.keys(assets).filter(name => name.endsWith('.css') && name !== GLOBAL_CSS);
                    if (stray.length) {
                        compilation.errors.push(new webpack.WebpackError(
                            `CSS emitted outside ${GLOBAL_CSS}: ${stray.join(', ')}. ` +
                            `Only ${GLOBAL_CSS} is linked (templates/layout.html); ` +
                            `import stylesheets in js/layout-globals.js instead.`
                        ));
                    }
                }
            );
        });
    }
}

// auto-discovery of ai-addons
const aiAddonEntries = fs.readdirSync(__dirname + '/../ai_addons')
    .filter(dir => !['__pycache__'].includes(dir))
    .filter(dir => fs.statSync(__dirname + '/../ai_addons/' + dir).isDirectory())
    .reduce((entries, dir) => {
        const staticPath = __dirname + '/../ai_addons/' + dir + '/static/';
        if (fs.existsSync(staticPath)) {
            fs.readdirSync(staticPath)
                .filter(file => file.endsWith('.js'))
                .forEach(file => {
                    const name = path.basename(file, '.js');
                    entries[name] = staticPath + file;
                });
        }
        return entries;
    }, {});

const config = {
    mode: NODE_ENV,
    devtool: NODE_ENV === 'development' ? 'eval' : false,
    entry: {
        layout_globals: __dirname + '/js/layout-globals.js',
        requirements: __dirname + '/js/requirements.js',
        variables: __dirname + '/js/variables.js',
        variable_import: __dirname + '/js/variable-import.js',
        //stats: __dirname + '/js/stats.js',
        //tags: __dirname + '/js/tags.js',
        simulator_tab: __dirname + '/js/simulator-tab.js',
        simulator_modal: __dirname + '/js/simulator-modal.js',
        example_blueprint: __dirname + '/../example_blueprint/static/example_blueprint.js',
        quickchecks: __dirname + '/../quickchecks/static/quickchecks.js',
        tags: __dirname + '/../tags/static/tags.js',
        statistics: __dirname + '/../statistics/static/statistics.js',
        ultimate: __dirname + '/../ultimate/static/ultimate.js',
        ultimate_tab: __dirname + '/../ultimate/static/ultimate-tab.js',
        telemetry: __dirname + '/../telemetry/static/telemetry.js',
        telemetry_frontend: __dirname + '/../telemetry/static/telemetry_frontend.js',
        ...aiAddonEntries,
    },
    output: {
        filename: '[name]-bundle.js',
        path: __dirname + '/dist',
        clean: true,
        publicPath: "./static/dist/"
    },
    resolve: {
        extensions: ['.js', '.jsx', '.css'],
        modules: [path.resolve(__dirname, 'node_modules'), 'node_modules']
    },
    module: {
        rules: [
            {
                test: /\.[cm]?js$/,
                include: /node_modules/,
                loader: path.resolve(__dirname, 'strip-source-map-url-loader.js')
            },
            {
                test: /\.css$/,
                use: [
                    MiniCssExtractPlugin.loader,
                    'css-loader'
                ]
            },
            {
                test: /\.(scss)$/,
                use: [
                    MiniCssExtractPlugin.loader,
                    { loader: 'css-loader' },
                    {
                        loader: 'postcss-loader',
                        options: {
                            postcssOptions: {
                                plugins: [
                                    //require('precss-v8'),
                                    require('autoprefixer')
                                ]
                            }
                        }
                    },
                    {
                        loader: 'sass-loader',
                        options: {
                            implementation: require("sass"),
                            // the legacy JS API of Sass is deprecated
                            api: "modern-compiler",
                            sassOptions: {
                                // Bootstrap 5 itself still uses deprecated Sass features (@import, global functions);
                                // only show the deprecation warnings of our own stylesheets
                                quietDeps: true
                            }
                        }
                    }
                ]
            },
            {
                test: /\.(jpe?g|png|gif)$/i,
                loader: "file-loader"
            },
        ]
    },
    performance: {
        maxAssetSize: 1024 * 1024,
        maxEntrypointSize: 2 * 1024 * 1024
    },
    optimization: {
        splitChunks: {
            cacheGroups: {
                commons: {
                    name: "commons",
                    chunks: "initial",
                    minChunks: 2
                }
            }
        }
    },
    plugins: [
        new webpack.ProvidePlugin({
            $: 'jquery',
            jQuery: 'jquery'
        }),
        new MiniCssExtractPlugin({ filename: '[name].css' }),
        new OnlyGlobalCssPlugin()
    ]
};

module.exports = config;