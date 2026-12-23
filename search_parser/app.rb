require "sinatra/base"
require "sinatra/namespace"
require "puma"
require "mlibrary_search_parser"
require "yaml"
require "active_support"
require "active_support/core_ext/hash/indifferent_access"
require_relative "lib/services"
require_relative "lib/metrics"
require_relative "lib/mlibrary_search_parser_transformer_sometimes_quoted_local_params"
require_relative "lib/datastore"
require "debug" if S.app_env == "development"

Metrics::Yabeda.configure!

module SearchParser
  DATASTORES = {
    catalog: SearchParser::Datastore::Solr.for("./config/catalog.yaml"),
    onlinejournals: SearchParser::Datastore::Solr.for("./config/onlinejournals.yaml"),
    databases: SearchParser::Datastore::Solr.for("./config/databases.yaml"),
    articles: SearchParser::Datastore::Primo.for("./config/articles.yaml"),
    guidesandmore: SearchParser::Datastore::Solr.for("./config/guidesandmore.yaml")
  }

  def self.solr_datastores
    self::DATASTORES.values.select { |x| x.class.name.split("::").last == "Solr" }
  end

  def self.get_datastore(datastore)
    self::DATASTORES[datastore]
  end
end

class SearchParser::Application < Sinatra::Base
  register Sinatra::Namespace
  set :host_authorization, {permitted_hosts: []}
  SearchParser.solr_datastores.each do |datastore|
    namespace "/#{datastore}" do
      if datastore.has_route?("search")
        get "/search" do
          headers "metrics.route" => "#{datastore}/search"
          content_type :json
          solr_params = datastore.search_solr_query(params)
          response = datastore.search(solr_params)
          response.body.to_json
        end
      end
      if datastore.has_route?("academic_disciplines")
        get "/academic_disciplines" do
          headers "metrics.route" => "#{datastore}/academic_disciplines"
          content_type :json
          solr_params = datastore.academic_discipline_solr_query(params)
          response = datastore.search(solr_params)

          response.body.to_json
        end
      end
      if datastore.has_route?("browse_academic_discipline")
        get "/browse_academic_discipline/:academic_discipline" do |academic_discipline|
          headers "metrics.route" => "#{datastore}/browse_academic_discipline"

          content_type :json
          solr_params = datastore.browse_academic_discipline_solr_query(params: params, ad: academic_discipline)
          response = datastore.search(solr_params)

          response.body.to_json
        end
      end
    end
  end
  namespace "/articles" do
    get "/search" do
      headers "metrics.route" => "articles/search"
      content_type :json
      query_params = {
        q: params["q"] || "",
        sort: params[:sort] || "rank",
        offset: params[:offset] || 0,
        limit: params[:limit] || 10
      }
      [:qInclude, :qExclude, :pcAvailability].each do |field|
        query_params[field] = params[field.to_s] if params[field.to_s]
      end
      S.logger.info("primo_params", **query_params)
      conn = Faraday.new(
        headers: {"Content-Type" => "application/json",
                  "Accept" => "application/json",
                  "Authorization" => "apikey #{S.primo_api_key}"}
      ) do |f|
        f.request :json
        f.response :json
      end

      response = conn.get("https://api-na.hosted.exlibrisgroup.com/primo/v1/search", SearchParser.get_datastore(:articles).primo_query(query_params))
      S.logger.info("primo_request", url: response.url.to_str)
      response.body.to_json
    end
  end
end
