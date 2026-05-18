FROM eclipse-temurin:21-jre-alpine

ARG FUSEKI_VERSION=5.6.0

RUN wget -q https://archive.apache.org/dist/jena/binaries/apache-jena-fuseki-${FUSEKI_VERSION}.tar.gz \
    && tar -xzf apache-jena-fuseki-${FUSEKI_VERSION}.tar.gz \
    && mv apache-jena-fuseki-${FUSEKI_VERSION} /opt/fuseki \
    && rm apache-jena-fuseki-${FUSEKI_VERSION}.tar.gz

EXPOSE 3030

ENTRYPOINT ["/opt/fuseki/fuseki-server", "--conf", "/opt/fuseki/config.ttl"]
