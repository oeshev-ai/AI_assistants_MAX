--
-- PostgreSQL database dump
--

\restrict af99LODLgONnTpd3cNRJZr6n0nzq8NTV84O8qxdKuTk3FVjFjWbMRNuEcefIyYc

-- Dumped from database version 16.16 (Debian 16.16-1.pgdg13+1)
-- Dumped by pg_dump version 16.16 (Debian 16.16-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: vector; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;


--
-- Name: EXTENSION vector; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION vector IS 'vector data type and ivfflat and hnsw access methods';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: memory_chunks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.memory_chunks (
    id uuid NOT NULL,
    file_id uuid NOT NULL,
    user_id bigint NOT NULL,
    ord integer NOT NULL,
    page integer,
    content text NOT NULL,
    embedding public.vector(1024) NOT NULL,
    embedding_model text NOT NULL,
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('russian'::regconfig, content)) STORED
);


--
-- Name: memory_facts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.memory_facts (
    id uuid NOT NULL,
    user_id bigint NOT NULL,
    fact text NOT NULL,
    embedding public.vector(1024) NOT NULL,
    embedding_model text NOT NULL,
    source_kind text NOT NULL,
    source_ref text,
    confidence real DEFAULT 1.0 NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    superseded_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    last_used_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT memory_facts_fact_check CHECK (((char_length(fact) >= 1) AND (char_length(fact) <= 300))),
    CONSTRAINT memory_facts_source_kind_check CHECK ((source_kind = ANY (ARRAY['explicit'::text, 'dialogue'::text, 'file'::text]))),
    CONSTRAINT memory_facts_status_check CHECK ((status = ANY (ARRAY['active'::text, 'superseded'::text])))
);


--
-- Name: memory_files; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.memory_files (
    id uuid NOT NULL,
    user_id bigint NOT NULL,
    filename text NOT NULL,
    mime text NOT NULL,
    size_bytes bigint NOT NULL,
    sha256 text NOT NULL,
    s3_key text NOT NULL,
    kind text NOT NULL,
    status text DEFAULT 'queued'::text NOT NULL,
    error_code text,
    chunks_count integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    ready_at timestamp with time zone,
    facts_status text DEFAULT 'none'::text NOT NULL,
    facts_count integer DEFAULT 0 NOT NULL,
    processing_at timestamp with time zone,
    facts_processing_at timestamp with time zone,
    CONSTRAINT memory_files_facts_status_check CHECK ((facts_status = ANY (ARRAY['none'::text, 'queued'::text, 'processing'::text, 'done'::text, 'failed'::text]))),
    CONSTRAINT memory_files_kind_check CHECK ((kind = ANY (ARRAY['pdf'::text, 'text'::text, 'transcript'::text, 'vision'::text, 'scan'::text, 'docx'::text]))),
    CONSTRAINT memory_files_status_check CHECK ((status = ANY (ARRAY['queued'::text, 'processing'::text, 'ready'::text, 'failed'::text])))
);


--
-- Name: schema_migrations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.schema_migrations (
    version integer NOT NULL,
    applied_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: memory_chunks memory_chunks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memory_chunks
    ADD CONSTRAINT memory_chunks_pkey PRIMARY KEY (id);


--
-- Name: memory_facts memory_facts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memory_facts
    ADD CONSTRAINT memory_facts_pkey PRIMARY KEY (id);


--
-- Name: memory_files memory_files_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memory_files
    ADD CONSTRAINT memory_files_pkey PRIMARY KEY (id);


--
-- Name: schema_migrations schema_migrations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.schema_migrations
    ADD CONSTRAINT schema_migrations_pkey PRIMARY KEY (version);


--
-- Name: memory_chunks_file; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX memory_chunks_file ON public.memory_chunks USING btree (file_id, ord);


--
-- Name: memory_chunks_hnsw; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX memory_chunks_hnsw ON public.memory_chunks USING hnsw (embedding public.vector_cosine_ops);


--
-- Name: memory_chunks_tsv; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX memory_chunks_tsv ON public.memory_chunks USING gin (tsv);


--
-- Name: memory_facts_decay; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX memory_facts_decay ON public.memory_facts USING btree (last_used_at) WHERE ((status = 'active'::text) AND (source_kind = 'dialogue'::text));


--
-- Name: memory_facts_hnsw; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX memory_facts_hnsw ON public.memory_facts USING hnsw (embedding public.vector_cosine_ops);


--
-- Name: memory_facts_superseded; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX memory_facts_superseded ON public.memory_facts USING btree (created_at) WHERE (status = 'superseded'::text);


--
-- Name: memory_facts_user_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX memory_facts_user_active ON public.memory_facts USING btree (user_id, created_at DESC) WHERE (status = 'active'::text);


--
-- Name: memory_files_facts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX memory_files_facts ON public.memory_files USING btree (user_id, facts_status);


--
-- Name: memory_files_failed; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX memory_files_failed ON public.memory_files USING btree (created_at) WHERE (status = 'failed'::text);


--
-- Name: memory_files_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX memory_files_user ON public.memory_files USING btree (user_id, created_at DESC);


--
-- Name: memory_files_user_sha; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX memory_files_user_sha ON public.memory_files USING btree (user_id, sha256);


--
-- Name: memory_chunks memory_chunks_file_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memory_chunks
    ADD CONSTRAINT memory_chunks_file_id_fkey FOREIGN KEY (file_id) REFERENCES public.memory_files(id) ON DELETE CASCADE;


--
-- Name: memory_facts memory_facts_superseded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memory_facts
    ADD CONSTRAINT memory_facts_superseded_by_fkey FOREIGN KEY (superseded_by) REFERENCES public.memory_facts(id);


--
-- PostgreSQL database dump complete
--

\unrestrict af99LODLgONnTpd3cNRJZr6n0nzq8NTV84O8qxdKuTk3FVjFjWbMRNuEcefIyYc

